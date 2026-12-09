"""Extract Ordersheet, PI, and shipment previews from xlsx or PDF."""
from __future__ import annotations

import json
import logging
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from apps.boms.import_parser import MAX_IMPORT_BYTES, MAX_ITEM_ROWS
from apps.boms.smart_extract import (
    MAX_GEMINI_CALLS,
    MAX_PDF_PAGES,
    BomSmartExtractError,
    _asText,
    _geminiJson,
    _pdfHasText,
    _renderPdfPages,
)
from apps.logistics.document_builder import AIR_CI, AIR_PL, SEA_INVOICE, SEA_PACK
from apps.ordersheets.import_parser import (
    OrdersheetImportError,
    detectOrdersheetLayout,
    parseOrdersheetWorkbook,
)
from apps.proformas.import_parser import ProformaImportError, parseProformaWorkbook

logger = logging.getLogger(__name__)

TARGET_ORDERSHEET = "ordersheet"
TARGET_PROFORMA = "proforma"
TARGET_SHIPMENT = "shipment"
TARGETS = (TARGET_ORDERSHEET, TARGET_PROFORMA, TARGET_SHIPMENT)

ITEM_FIELDS = {
    TARGET_ORDERSHEET: (
        "description",
        "model_no",
        "quantity",
        "spare_quantity",
        "note_link",
        "hs_code",
    ),
    TARGET_PROFORMA: (
        "model_name",
        "quantity",
        "unit_price",
        "real_price",
        "remark",
    ),
    TARGET_SHIPMENT: (
        "description",
        "name_cn",
        "quantity",
        "qty_per_carton",
        "cartons",
        "gross_per_carton",
        "net_per_carton",
        "length_cm",
        "width_cm",
        "height_cm",
        "hs_code",
        "unit_price",
        "shipping_mark",
        "material",
        "brand",
        "art_no",
    ),
}

ALIASES = {
    "description": ["description", "品名", "상품명", "product", "item name", "goods"],
    "model_name": ["model", "品名", "상품명", "product", "item", "description"],
    "model_no": ["model", "型号", "규격", "spec", "art"],
    "quantity": ["quantity", "qty", "数量", "수량", "pcs"],
    "spare_quantity": ["spare", "备品", "여분"],
    "unit_price": ["unit price", "单价", "단가", "price"],
    "real_price": ["real price", "实际价格", "cost", "원가"],
    "remark": ["remark", "备注", "비고", "note"],
    "note_link": ["note", "备注", "link"],
    "hs_code": ["hs code", "hscode", "hs"],
    "name_cn": ["中文", "chinese", "cn name"],
    "cartons": ["carton", "箱数", "ctn", "ctns"],
    "qty_per_carton": ["qty/ctn", "每箱", "pcs/ctn"],
    "gross_per_carton": ["g.w", "gross", "毛重"],
    "net_per_carton": ["n.w", "net", "净重"],
    "length_cm": ["length", "长"],
    "width_cm": ["width", "宽"],
    "height_cm": ["height", "高"],
    "shipping_mark": ["shipping mark", "唛头"],
    "material": ["material", "材质"],
    "brand": ["brand", "品牌"],
    "art_no": ["art", "货号"],
}


class DocumentSmartError(Exception):
    def __init__(self, code: str, message: str, errors=None):
        self.code = code
        self.message = message
        self.errors = errors
        super().__init__(message)


def _num(value):
    text = _asText(value).replace(",", "")
    if not text or text.startswith("="):
        return None
    try:
        return str(Decimal(text))
    except (InvalidOperation, ValueError):
        return None


def _dateText(value) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = _asText(value)
    return text[:10] if text else ""


def _emptyPreview(kind: str) -> dict:
    return {
        "target_kind": kind,
        "header": {},
        "items": [],
        "issues": [],
        "source_meta": {},
        "order_mismatch": False,
    }


def _row(kind: str, values: dict, *, source: dict, issues: list | None = None) -> dict:
    item = {field: values.get(field) if values.get(field) is not None else "" for field in ITEM_FIELDS[kind]}
    for field in ("quantity", "spare_quantity", "unit_price", "real_price", "cartons", "qty_per_carton", "gross_per_carton", "net_per_carton", "length_cm", "width_cm", "height_cm"):
        if field in item and item[field] == "":
            item[field] = None
    if kind != TARGET_SHIPMENT and item.get("quantity") in (None, ""):
        item["quantity"] = "0"
    issues = list(issues or [])
    if item.get("quantity") is None:
        issues.append("quantity_missing")
    name = item.get("description") or item.get("model_name") or ""
    if not str(name).strip():
        issues.append("name_missing")
    item.update(
        line_no=values.get("line_no") or 0,
        excluded=False,
        issues=issues,
        source=source,
        image_bytes=values.get("image_bytes"),
        has_image=bool(values.get("image_bytes")),
    )
    return item


def _markOrder(preview: dict, expected_order_no: str) -> dict:
    header = preview.setdefault("header", {})
    file_no = _asText(header.get("file_order_no") or preview.get("file_order_no"))
    header["file_order_no"] = file_no
    expected = _asText(expected_order_no)
    mismatch = bool(file_no and expected and file_no != expected)
    preview["order_mismatch"] = mismatch
    issues = [x for x in (preview.get("issues") or []) if "订单号" not in str(x)]
    if mismatch:
        issues.append(f"文件订单号 {file_no} 与当前订单 {expected} 不一致")
    preview["issues"] = issues
    preview.pop("file_order_no", None)
    return preview


def _fromOrdersheet(parsed: dict) -> dict:
    header = dict(parsed.get("header") or {})
    for key in ("order_date", "export_date"):
        header[key] = _dateText(header.get(key))
    header["file_order_no"] = _asText(parsed.get("file_order_no"))
    items = []
    for idx, row in enumerate(parsed.get("items") or [], start=1):
        item = _row(
            TARGET_ORDERSHEET,
            {
                "line_no": idx,
                "description": row.get("description") or "",
                "model_no": row.get("model_no") or "",
                "quantity": _num(row.get("quantity")) or "0",
                "spare_quantity": _num(row.get("spare_quantity")) or "0",
                "note_link": row.get("note_link") or "",
                "hs_code": row.get("hs_code") or "",
                "image_bytes": row.get("image_bytes"),
            },
            source={"sheet": "Ordersheet", "row": idx},
        )
        extras = [blob for blob in (row.get("extra_image_bytes") or []) if blob]
        item["extra_image_bytes"] = extras
        if extras:
            item["has_image"] = True
        items.append(item)
    return {
        **_emptyPreview(TARGET_ORDERSHEET),
        "header": header,
        "items": items,
        "issues": list(parsed.get("warnings") or []),
        "source_meta": {"layout": parsed.get("layout") or ""},
    }


def _fromProforma(parsed: dict) -> dict:
    header = dict(parsed.get("header") or {})
    header["issue_date"] = _dateText(header.get("issue_date"))
    for key in ("exchange_rate", "order_amount_krw", "freight_amount"):
        if header.get(key) is not None:
            header[key] = _num(header.get(key)) or ""
    header["file_order_no"] = _asText(parsed.get("file_order_no"))
    items = []
    for idx, row in enumerate(parsed.get("items") or [], start=1):
        items.append(
            _row(
                TARGET_PROFORMA,
                {
                    "line_no": idx,
                    "model_name": row.get("model_name") or "",
                    "quantity": _num(row.get("quantity")) or "0",
                    "unit_price": _num(row.get("unit_price")) or "0",
                    "real_price": _num(row.get("real_price")) or "0",
                    "remark": row.get("remark") or "",
                    "image_bytes": row.get("image_bytes"),
                },
                source={"sheet": "PI", "row": idx},
            )
        )
    return {
        **_emptyPreview(TARGET_PROFORMA),
        "header": header,
        "items": items,
        "issues": list(parsed.get("warnings") or []),
    }


def _cell(ws, row: int, col: int):
    value = ws.cell(row, col).value
    return value


def _parseAir(wb) -> dict:
    ci = wb[AIR_CI]
    pl = wb[AIR_PL] if AIR_PL in wb.sheetnames else None
    header = {
        "transport_mode": "air",
        "invoice_no": _asText(_cell(ci, 2, 3)),
        "consignee_name": _asText(_cell(ci, 7, 1))[:200],
        "consignee_address": _asText(_cell(ci, 8, 1))[:500],
        "port_of_loading": _asText(_cell(ci, 17, 1))[:100],
        "final_destination": _asText(_cell(ci, 17, 2))[:100],
        "bl_no": _asText(_cell(ci, 8, 3))[:100],
        "payment_type": "collect",
    }
    length = _num(_cell(pl, 21, 6)) if pl is not None else None
    width = _num(_cell(pl, 21, 7)) if pl is not None else None
    height = _num(_cell(pl, 21, 8)) if pl is not None else None
    items = []
    issues = []
    if length or width or height:
        issues.append("空运尺寸取自装箱单统一栏，已写入各行供核对")
    for offset in range(MAX_ITEM_ROWS):
        row = 22 + offset
        description = _asText(_cell(ci, row, 2))
        if not description:
            break
        if description.lower().startswith("total"):
            break
        pack_row = 24 + offset
        pack_desc = _asText(_cell(pl, pack_row, 2)) if pl is not None else ""
        row_issues = []
        if pack_desc and pack_desc != description:
            row_issues.append("pack_name_diff")
            issues.append(f"第 {offset + 1} 行装箱品名与发票不一致，未另计一行")
        items.append(
            _row(
                TARGET_SHIPMENT,
                {
                    "line_no": offset + 1,
                    "description": description[:300],
                    "name_cn": _asText(_cell(ci, row, 3))[:200],
                    "quantity": _num(_cell(ci, row, 4)),
                    "unit_price": _num(_cell(ci, row, 5)),
                    "hs_code": _asText(_cell(ci, row, 7))[:50],
                    "cartons": _num(_cell(pl, pack_row, 5)) if pl is not None else _num(_asText(_cell(ci, row, 1)).replace("CTNS", "")),
                    "gross_per_carton": _num(_cell(pl, pack_row, 6)) if pl is not None else None,
                    "length_cm": length,
                    "width_cm": width,
                    "height_cm": height,
                },
                source={"sheet": AIR_CI, "row": row},
                issues=row_issues,
            )
        )
    if not items:
        raise DocumentSmartError("DOC_SMART_EMPTY", "未解析到出货明细")
    return {**_emptyPreview(TARGET_SHIPMENT), "header": header, "items": items, "issues": issues, "source_meta": {"transport_mode": "air"}}


def _parseSea(wb) -> dict:
    pack = wb[SEA_PACK]
    invoice = wb[SEA_INVOICE] if SEA_INVOICE in wb.sheetnames else None
    header = {
        "transport_mode": "sea",
        "invoice_date": _dateText(_cell(pack, 3, 9)),
        "payment_terms": _asText(_cell(pack, 5, 9))[:50],
        "consignee_name": _asText(_cell(pack, 7, 1))[:200],
        "consignee_address": _asText(_cell(pack, 8, 1))[:500],
        "port_of_loading": _asText(_cell(pack, 11, 1))[:100],
        "final_destination": _asText(_cell(pack, 11, 8))[:100],
        "payment_type": "collect",
    }
    items = []
    issues = []
    for offset in range(MAX_ITEM_ROWS):
        row = 14 + offset
        description = _asText(_cell(pack, row, 4))
        if not description:
            break
        inv_price = _num(_cell(invoice, 16 + offset, 5)) if invoice is not None else None
        cartons = _num(_cell(pack, row, 11))
        if cartons is None and isinstance(_cell(pack, row, 11), str) and str(_cell(pack, row, 11)).startswith("="):
            issues.append(f"第 {offset + 1} 行箱数为公式且无缓存，请核对")
        items.append(
            _row(
                TARGET_SHIPMENT,
                {
                    "line_no": offset + 1,
                    "shipping_mark": _asText(_cell(pack, row, 2))[:200],
                    "description": description[:300],
                    "name_cn": _asText(_cell(pack, row, 5))[:200],
                    "material": _asText(_cell(pack, row, 6))[:100],
                    "brand": _asText(_cell(pack, row, 7))[:100],
                    "art_no": _asText(_cell(pack, row, 8))[:100],
                    "quantity": _num(_cell(pack, row, 9)),
                    "qty_per_carton": _num(_cell(pack, row, 10)),
                    "cartons": cartons,
                    "gross_per_carton": _num(_cell(pack, row, 12)),
                    "net_per_carton": _num(_cell(pack, row, 14)),
                    "length_cm": _num(_cell(pack, row, 16)),
                    "width_cm": _num(_cell(pack, row, 17)),
                    "height_cm": _num(_cell(pack, row, 18)),
                    "hs_code": _asText(_cell(pack, row, 21))[:50],
                    "unit_price": inv_price,
                },
                source={"sheet": SEA_PACK, "row": row},
            )
        )
    if not items:
        raise DocumentSmartError("DOC_SMART_EMPTY", "未解析到出货明细")
    return {**_emptyPreview(TARGET_SHIPMENT), "header": header, "items": items, "issues": issues, "source_meta": {"transport_mode": "sea"}}


def _tryStandard(file_bytes: bytes, kind: str) -> dict | None:
    if kind == TARGET_ORDERSHEET:
        try:
            wb = load_workbook(BytesIO(file_bytes), data_only=False)
        except Exception:
            return None
        try:
            ws = wb.active
            if ws is None:
                return None
            a1 = _asText(ws["A1"].value).lower()
            c1 = _asText(ws["C1"].value).lower()
            if "order sheet" not in a1 and "customer" not in c1:
                return None
            layout = detectOrdersheetLayout(ws)
            if layout == "legacy" and "order sheet" not in a1:
                return None
        finally:
            wb.close()
        try:
            return _fromOrdersheet(parseOrdersheetWorkbook(file_bytes))
        except OrdersheetImportError:
            return None
    if kind == TARGET_PROFORMA:
        try:
            return _fromProforma(parseProformaWorkbook(file_bytes))
        except ProformaImportError:
            return None
    try:
        wb = load_workbook(BytesIO(file_bytes), data_only=True)
    except Exception:
        return None
    try:
        names = set(wb.sheetnames)
        air = AIR_CI in names
        sea = SEA_PACK in names
        if air and sea:
            air_preview = _parseAir(wb)
            sea_preview = _parseSea(wb)
            chosen = air_preview if len(air_preview["items"]) >= len(sea_preview["items"]) else sea_preview
            chosen["issues"] = list(chosen.get("issues") or []) + ["工作簿同时含空运与海运表，已采用明细更多的一种"]
            return chosen
        if air:
            return _parseAir(wb)
        if sea:
            return _parseSea(wb)
        return None
    except DocumentSmartError:
        return None
    finally:
        wb.close()


def _guessMap(headers: list[str], kind: str) -> dict[str, int]:
    mapping = {}
    used = set()
    for field in ITEM_FIELDS[kind]:
        aliases = [a.lower() for a in ALIASES.get(field, [])]
        best = None
        for idx, header in enumerate(headers):
            if idx in used:
                continue
            text = header.lower()
            if not text:
                continue
            for alias in aliases:
                if alias and alias in text:
                    score = len(alias)
                    if best is None or score > best[0]:
                        best = (score, idx)
                    break
        if best:
            mapping[field] = best[1]
            used.add(best[1])
    name_field = "model_name" if kind == TARGET_PROFORMA else "description"
    return mapping if name_field in mapping else mapping


def _aiMap(kind: str, headers, sample, user_id) -> tuple[dict, list, int]:
    fields = ", ".join(ITEM_FIELDS[kind])
    prompt = (
        "Map this spreadsheet to ERP document fields. Return JSON only: "
        '{"column_map": {"field": "A"}, "header": {}, "issues": []}. '
        f"target={kind}. Allowed item fields: {fields}. "
        "header may include file_order_no, transport_mode, customer_display, pi_no, consignee_name, invoice_no. "
        "Use Excel letters. Do not invent values. "
        f"Headers: {headers}. Sample: {json.dumps(sample, ensure_ascii=False)[:4000]}"
    )
    try:
        data, calls = _geminiJson(prompt, user_id=user_id)
    except BomSmartExtractError as exc:
        raise DocumentSmartError(exc.code.replace("BOM_", "DOC_"), exc.message) from exc
    column_map = {}
    letters = {get_column_letter(i): i - 1 for i in range(1, 21)}
    for field, letter in (data.get("column_map") or {}).items():
        if field not in ITEM_FIELDS[kind] or not isinstance(letter, str):
            continue
        key = "".join(ch for ch in letter.upper() if ch.isalpha())
        if key in letters:
            column_map[field] = letters[key]
    return column_map, list(data.get("issues") or []), calls


def _extractHetero(file_bytes: bytes, kind: str, user_id) -> tuple[dict, int]:
    try:
        wb = load_workbook(BytesIO(file_bytes), data_only=False)
    except Exception as exc:
        raise DocumentSmartError("DOC_SMART_INVALID_FILE", "无法打开 Excel") from exc
    calls = 0
    try:
        ws = wb.active
        header_row = None
        headers = []
        for row in range(1, 16):
            vals = [_asText(ws.cell(row, col).value) for col in range(1, 21)]
            if sum(1 for value in vals if value) >= 3:
                header_row = row
                headers = vals
                break
        if header_row is None:
            raise DocumentSmartError("DOC_SMART_NO_HEADER", "未找到表头行")
        column_map = _guessMap(headers, kind)
        name_field = "model_name" if kind == TARGET_PROFORMA else "description"
        issues = []
        ai_header = {}
        if name_field not in column_map or "quantity" not in column_map:
            sample = []
            for row in range(header_row + 1, header_row + 6):
                sample.append({get_column_letter(col): _asText(ws.cell(row, col).value) for col in range(1, 13) if _asText(ws.cell(row, col).value)})
            try:
                ai_map, issues, calls = _aiMap(kind, headers, sample, user_id)
                column_map.update(ai_map)
            except DocumentSmartError as exc:
                logger.info("document hetero map failed kind=%s err=%s", kind, exc.message)
                issues = ["列映射 AI 不可用，已使用本地猜测"]
        if name_field not in column_map:
            raise DocumentSmartError("DOC_SMART_NO_NAME_COL", "无法识别品名列")
        items = []
        for offset in range(MAX_ITEM_ROWS):
            row = header_row + 1 + offset
            values = {}
            for field, idx in column_map.items():
                raw = ws.cell(row, idx + 1).value
                values[field] = _num(raw) if field in ("quantity", "spare_quantity", "unit_price", "real_price", "cartons", "qty_per_carton", "gross_per_carton", "net_per_carton", "length_cm", "width_cm", "height_cm") else _asText(raw)
            if not any(values.values()):
                if items:
                    break
                continue
            values["line_no"] = len(items) + 1
            items.append(_row(kind, values, source={"sheet": ws.title, "row": row, "cell": f"{get_column_letter(column_map[name_field] + 1)}{row}"}))
        if not items:
            raise DocumentSmartError("DOC_SMART_EMPTY", "未解析到明细")
        header = {"transport_mode": "air"} if kind == TARGET_SHIPMENT else {}
        header.update(ai_header)
        if kind == TARGET_SHIPMENT and header.get("transport_mode") not in ("air", "sea"):
            header["transport_mode"] = ""
            issues.append("未能确定空运或海运，请在预览中选择")
        return {**_emptyPreview(kind), "header": header, "items": items, "issues": issues, "column_map": column_map}, calls
    finally:
        wb.close()


def _itemsFromAi(kind: str, data: dict, *, source: dict) -> list[dict]:
    items = []
    for idx, row in enumerate(data.get("items") or [], start=1):
        if not isinstance(row, dict):
            continue
        values = {"line_no": idx}
        for field in ITEM_FIELDS[kind]:
            raw = row.get(field)
            if field in ("quantity", "spare_quantity", "unit_price", "real_price", "cartons", "qty_per_carton", "gross_per_carton", "net_per_carton", "length_cm", "width_cm", "height_cm"):
                values[field] = _num(raw)
            else:
                values[field] = _asText(raw)
        issues = ["uncertain_ocr"] if row.get("uncertain") else []
        items.append(_row(kind, values, source=source, issues=issues))
    return items


def _extractPdf(file_bytes: bytes, kind: str, user_id) -> tuple[dict, int, str]:
    if len(file_bytes) > MAX_IMPORT_BYTES:
        raise DocumentSmartError("DOC_SMART_TOO_LARGE", f"文件过大，上限 {MAX_IMPORT_BYTES // (1024 * 1024)}MB")
    try:
        has_text, page_count, pages = _pdfHasText(file_bytes)
    except BomSmartExtractError as exc:
        raise DocumentSmartError(exc.code.replace("BOM_", "DOC_"), exc.message) from exc
    calls = 0
    fields = ", ".join(ITEM_FIELDS[kind])
    prompt_base = (
        f"Extract one {kind} document. Return JSON only: "
        '{"header": {}, "items": [{"description": "", "quantity": ""}], "issues": [], "partial_pages": []}. '
        f"Allowed item fields: {fields}. Missing values must be null, never guessed as zero. "
        "Do not add the same item twice when it appears on both invoice and packing pages; merge fields. "
        "Mark uncertain item with uncertain=true."
    )
    if has_text:
        payload = json.dumps([{"page": p["page"], "text": p["text"][:2500], "tables": p["tables"][:4]} for p in pages], ensure_ascii=False)[:12000]
        try:
            data, n = _geminiJson(prompt_base + " Source text: " + payload, user_id=user_id)
            calls += n
        except BomSmartExtractError as exc:
            raise DocumentSmartError(exc.code.replace("BOM_", "DOC_"), exc.message) from exc
        items = _itemsFromAi(kind, data, source={"kind": "text_pdf"})
        if not items:
            raise DocumentSmartError("DOC_SMART_EMPTY", "未从文字 PDF 识别到明细")
        header = data.get("header") if isinstance(data.get("header"), dict) else {}
        issues = list(data.get("issues") or [])
        partial = data.get("partial_pages") or []
        if partial:
            issues.append(f"以下页未完整识别: {partial}")
        kind_name = "text_pdf"
        if any(not p.get("text") for p in pages):
            kind_name = "mixed_pdf"
        preview = {**_emptyPreview(kind), "header": header, "items": items, "issues": issues}
        return preview, calls, kind_name

    indexes = list(range(min(page_count, MAX_GEMINI_CALLS)))
    try:
        images = _renderPdfPages(file_bytes, indexes)
    except BomSmartExtractError as exc:
        raise DocumentSmartError(exc.code.replace("BOM_", "DOC_"), exc.message) from exc
    merged_items = []
    header = {}
    issues = []
    if page_count > len(indexes):
        issues.append(f"仅识别前 {len(indexes)} 页，其余页未识别")
    for idx, image in enumerate(images):
        if calls >= MAX_GEMINI_CALLS:
            issues.append("已达到单次 AI 调用上限")
            break
        try:
            data, n = _geminiJson(
                prompt_base,
                parts=[{"mime_type": "image/jpeg", "data": image}],
                user_id=user_id,
            )
            calls += n
        except BomSmartExtractError as exc:
            issues.append(f"第 {idx + 1} 页识别失败")
            continue
        if isinstance(data.get("header"), dict):
            header.update({k: v for k, v in data["header"].items() if v not in (None, "")})
        page_items = _itemsFromAi(kind, data, source={"kind": "scan_pdf", "page": idx + 1})
        merged_items.extend(page_items)
    if not merged_items:
        raise DocumentSmartError("DOC_SMART_EMPTY", "未从扫描 PDF 识别到明细")
    for i, item in enumerate(merged_items, start=1):
        item["line_no"] = i
    preview = {**_emptyPreview(kind), "header": header, "items": merged_items, "issues": issues}
    return preview, calls, "scan_pdf"


def extractDocumentPreview(
    *,
    file_bytes: bytes,
    filename: str,
    target_kind: str,
    user_id: int | None = None,
    expected_order_no: str = "",
) -> tuple[dict, int, str]:
    if target_kind not in TARGETS:
        raise DocumentSmartError("DOC_SMART_BAD_TARGET", "不支持的单据类型")
    if len(file_bytes) > MAX_IMPORT_BYTES:
        raise DocumentSmartError("DOC_SMART_TOO_LARGE", f"文件过大，上限 {MAX_IMPORT_BYTES // (1024 * 1024)}MB")
    name = (filename or "").lower()
    if name.endswith(".xlsx"):
        standard = _tryStandard(file_bytes, target_kind)
        if standard and standard.get("items"):
            return _markOrder(standard, expected_order_no), 0, "standard_xlsx"
        preview, calls = _extractHetero(file_bytes, target_kind, user_id)
        return _markOrder(preview, expected_order_no), calls, "hetero_xlsx"
    if name.endswith(".pdf"):
        preview, calls, source_kind = _extractPdf(file_bytes, target_kind, user_id)
        if target_kind == TARGET_SHIPMENT and preview["header"].get("transport_mode") not in ("air", "sea"):
            preview["header"]["transport_mode"] = ""
            preview["issues"] = list(preview.get("issues") or []) + ["请确认空运或海运"]
        return _markOrder(preview, expected_order_no), calls, source_kind
    raise DocumentSmartError("DOC_SMART_UNSUPPORTED", "仅支持 .xlsx 或 .pdf 文件")
