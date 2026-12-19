"""Extract BOM preview rows from standard/hetero xlsx and text/scan/mixed PDF."""
from __future__ import annotations

import json
import logging
from decimal import Decimal, InvalidOperation
from io import BytesIO

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from apps.boms.import_parser import (
    FIRST_DATA_ROW,
    MAX_IMPORT_BYTES,
    MAX_ITEM_ROWS,
    _asText,
    _extractImagesByRow,
    detectBomWorkbookKind,
    parseBomWorkbook,
)

logger = logging.getLogger(__name__)

MAX_PDF_PAGES = 40
MAX_GEMINI_CALLS = 8
SAMPLE_ROWS_FOR_AI = 8
FIELD_ALIASES = {
    # More specific aliases first within each field; seq_no before part_name.
    "seq_no": ["item no", "item#", "序号", "no.", "#", "no"],
    "part_name": [
        "part name",
        "part",
        "품명",
        "品名",
        "物料",
        "component",
        "name",
        "名称",
    ],
    "description": ["spec", "规格", "参数", "parameter", "description", "备注规格"],
    "quantity": ["q'ty", "qty", "数量", "用量", "usage", "pcs"],
    "unit_price": ["unit price", "unitprice", "单价", "price"],
    "amount": ["合计金额", "小计", "amount", "total"],
    "vendor_name": ["supplier", "供应商", "vendor"],
    "official_vendor": ["正式供应商", "official vendor"],
    "remark": ["remark", "note", "说明", "备注"],
    "level": ["level", "层级"],
    "group_label": ["group", "分组", "assy", "assembly"],
}


class BomSmartExtractError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


def _dec(value) -> Decimal | None:
    if value in (None, ""):
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, (int, float)):
        return Decimal(str(value))
    text = str(value).strip().replace(",", "").replace("￥", "").replace("¥", "")
    if not text:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def _empty_preview() -> dict:
    return {
        "header": {"title": "", "version": "V 1.0P", "doc_date": None, "author": ""},
        "items": [],
        "issues": [],
        "column_map": {},
        "source_meta": {},
    }


def _jsonSafeHeader(header: dict | None) -> dict:
    base = {"title": "", "version": "V 1.0P", "doc_date": None, "author": ""}
    data = dict(header or {})
    doc_date = data.get("doc_date")
    if hasattr(doc_date, "isoformat"):
        doc_date = doc_date.isoformat()
    base.update(
        {
            "title": (data.get("title") or "")[:200],
            "version": (data.get("version") or "V 1.0P")[:32],
            "doc_date": doc_date,
            "author": (data.get("author") or "")[:64],
        }
    )
    return base


def _standardPreviewFromParsed(parsed: dict) -> dict:
    preview = _empty_preview()
    preview["header"] = _jsonSafeHeader(parsed.get("header"))
    issues = []
    items = []
    for idx, row in enumerate(parsed.get("items") or [], start=1):
        price = row.get("unit_price")
        price_missing = False
        if row.get("row_type") == "item" and (price is None or price == ""):
            price_missing = True
        items.append(
            {
                "line_no": idx,
                "row_type": row.get("row_type") or "item",
                "seq_no": row.get("seq_no") or "",
                "group_label": row.get("group_label") or "",
                "level": row.get("level") or 0,
                "part_name": row.get("part_name") or "",
                "description": row.get("description") or "",
                "ref_no": row.get("ref_no") or "",
                "type1": row.get("type1") or "",
                "type_note": row.get("type_note") or "",
                "official_vendor": row.get("official_vendor") or "",
                "quantity": str(row.get("quantity") or "0"),
                "unit_price": str(price or "0"),
                "price_missing": price_missing,
                "vendor_name": row.get("vendor_name") or "",
                "vendor_contact": row.get("vendor_contact") or "",
                "vendor_phone": row.get("vendor_phone") or "",
                "remark": row.get("remark") or "",
                "source": {"kind": "standard_xlsx", "row": FIRST_DATA_ROW + idx - 1},
                "has_image": bool(row.get("image_bytes")),
                "image_bytes": row.get("image_bytes"),
                "excluded": False,
            }
        )
    preview["items"] = items
    preview["issues"] = issues
    preview["warnings"] = list(parsed.get("warnings") or [])
    return preview


def _guessColumnMap(headers: list[str]) -> dict[str, int]:
    mapping: dict[str, int] = {}
    used = set()
    normalized = [
        (header or "").strip().lower().replace("\n", " ") for header in headers
    ]
    for field, aliases in FIELD_ALIASES.items():
        best = None  # (score, idx)
        for idx, text in enumerate(normalized):
            if idx in used or not text:
                continue
            for alias in aliases:
                if text == alias or text.startswith(alias) or f" {alias}" in f" {text}":
                    score = len(alias)
                    if best is None or score > best[0]:
                        best = (score, idx)
                    break
        if best is not None:
            mapping[field] = best[1]
            used.add(best[1])
    return mapping


def _geminiJson(prompt: str, *, parts: list | None = None, user_id: int | None = None) -> tuple[dict, int]:
    """Call configured AI (default Kimi) for JSON; returns (data, call_count_increment)."""
    from apps.common.ai_client import AiNotConfiguredError, AiRequestError, generateJson
    from apps.common.gemini_translate import (
        GeminiRateLimitError,
        _check_circuit,
        _check_rate_limit,
        _record_failure,
        _record_success,
    )

    if user_id is not None:
        _check_rate_limit(user_id)
    _check_circuit()
    try:
        data = generateJson(prompt, image_parts=parts)
        _record_success()
    except AiNotConfiguredError as exc:
        raise BomSmartExtractError(
            "BOM_SMART_AI_NOT_CONFIGURED", "未配置 AI（Kimi）密钥，无法识别非标准文件"
        ) from exc
    except GeminiRateLimitError as exc:
        raise BomSmartExtractError("BOM_SMART_AI_RATE_LIMIT", "AI 调用过于频繁，请稍后重试") from exc
    except AiRequestError as exc:
        _record_failure()
        raise BomSmartExtractError("BOM_SMART_AI_FAILED", f"AI 识别失败: {exc}") from exc
    except BomSmartExtractError:
        raise
    except Exception as exc:
        _record_failure()
        raise BomSmartExtractError("BOM_SMART_AI_FAILED", f"AI 识别失败: {exc}") from exc

    if not isinstance(data, dict):
        raise BomSmartExtractError("BOM_SMART_AI_INVALID", "AI 返回非对象")
    return data, 1


def extractHeteroXlsx(file_bytes: bytes, *, user_id: int | None = None) -> tuple[dict, int, str]:
    """Return (preview, gemini_calls, source_kind)."""
    gemini_calls = 0
    try:
        wb = load_workbook(BytesIO(file_bytes), data_only=False)
        wb_values = load_workbook(BytesIO(file_bytes), data_only=True)
    except Exception as exc:
        raise BomSmartExtractError("BOM_IMPORT_INVALID_TEMPLATE", "无法打开 Excel") from exc

    try:
        ws = wb.active
        wv = wb_values[ws.title]
        # Find header row: first non-empty among top 15
        header_row = None
        headers: list[str] = []
        for r in range(1, 16):
            vals = [_asText(ws.cell(r, c).value) for c in range(1, 21)]
            nonempty = sum(1 for v in vals if v)
            if nonempty >= 3:
                header_row = r
                headers = vals
                break
        if header_row is None:
            raise BomSmartExtractError("BOM_SMART_NO_HEADER", "未找到表头行")

        column_map = _guessColumnMap(headers)
        need_ai = "part_name" not in column_map or "quantity" not in column_map
        if need_ai:
            sample = []
            for r in range(header_row + 1, header_row + 1 + SAMPLE_ROWS_FOR_AI):
                sample.append(
                    {
                        get_column_letter(c): _asText(ws.cell(r, c).value)
                        for c in range(1, min(21, len(headers) + 1))
                        if _asText(ws.cell(r, c).value)
                    }
                )
            prompt = (
                "You map a supplier BOM/parts sheet to ERP fields. "
                "Return JSON only: {\"column_map\": {\"part_name\": \"A\", "
                "\"description\": \"B\", \"quantity\": \"C\", \"unit_price\": \"D\", "
                "\"vendor_name\": \"E\", \"remark\": \"F\", \"seq_no\": \"G\", "
                "\"group_label\": \"H\"}, \"header_row\": 1, "
                "\"quantity_kind\": \"unit_usage|purchase_total|unknown\", "
                "\"issues\": [\"...\"]}. "
                "Use Excel column letters. Omit unknown fields. "
                f"Headers: {headers}. Sample rows: {json.dumps(sample, ensure_ascii=False)[:4000]}"
            )
            try:
                ai, n = _geminiJson(prompt, user_id=user_id)
                gemini_calls += n
                ai_map = ai.get("column_map") or {}
                letter_to_idx = {
                    get_column_letter(i): i - 1 for i in range(1, 21)
                }
                for field, letter in ai_map.items():
                    if isinstance(letter, str) and letter.upper() in letter_to_idx:
                        column_map[field] = letter_to_idx[letter.upper()]
                issues = list(ai.get("issues") or [])
                quantity_kind = ai.get("quantity_kind") or "unknown"
            except Exception as exc:
                logger.info("hetero xlsx AI map failed: %s", exc)
                issues = ["列映射 AI 不可用，已使用本地猜测"]
                quantity_kind = "unknown"
        else:
            issues = []
            quantity_kind = "unknown"

        if "part_name" not in column_map:
            raise BomSmartExtractError(
                "BOM_SMART_NO_PART_COL", "无法识别品名列，请检查表格或改用标准模板"
            )

        images = _extractImagesByRow(ws)
        items = []
        empty_streak = 0
        for offset in range(MAX_ITEM_ROWS):
            row = header_row + 1 + offset
            vals = [ws.cell(row, c).value for c in range(1, 21)]
            if all(v in (None, "") for v in vals):
                empty_streak += 1
                if empty_streak >= 3 and items:
                    break
                continue
            empty_streak = 0

            def cell(field: str):
                idx = column_map.get(field)
                if idx is None:
                    return None
                return ws.cell(row, idx + 1).value

            def cell_cached(field: str):
                idx = column_map.get(field)
                if idx is None:
                    return None
                return wv.cell(row, idx + 1).value

            part_name = _asText(cell("part_name"))
            description = _asText(cell("description"))
            blob = " ".join(_asText(v) for v in vals)
            if "合计" in blob or "total" == part_name.lower():
                continue
            if not part_name and not description:
                continue

            qty = _dec(cell_cached("quantity") if cell_cached("quantity") not in (None, "") else cell("quantity"))
            price_raw = cell("unit_price")
            price_cached = cell_cached("unit_price")
            price = _dec(price_cached if price_cached not in (None, "") else price_raw)
            price_missing = "unit_price" not in column_map or (
                price_raw in (None, "") and price_cached in (None, "")
            )

            row_type = "item"
            group_label = _asText(cell("group_label"))
            if group_label and not qty and price is None:
                row_type = "group"
                if not part_name:
                    part_name = group_label
            # Missing quote must stay as item + price_missing; never auto-promote to product.

            issue_codes = []
            if quantity_kind == "unknown" and qty is not None:
                issue_codes.append("quantity_kind_unknown")
            if price_missing and row_type == "item":
                issue_codes.append("price_missing")

            col_letter = (
                get_column_letter(column_map["part_name"] + 1)
                if "part_name" in column_map
                else "?"
            )
            items.append(
                {
                    "line_no": len(items) + 1,
                    "row_type": row_type,
                    "seq_no": _asText(cell("seq_no"))[:16],
                    "group_label": group_label[:64],
                    "level": int(_dec(cell("level")) or 0),
                    "part_name": part_name[:200],
                    "description": description,
                    "ref_no": "",
                    "type1": "",
                    "type_note": "",
                    "official_vendor": _asText(cell("official_vendor"))[:200],
                    "quantity": str(qty if qty is not None else "0"),
                    "unit_price": str(price if price is not None else "0"),
                    "price_missing": price_missing and row_type == "item",
                    "vendor_name": _asText(cell("vendor_name"))[:200],
                    "vendor_contact": "",
                    "vendor_phone": "",
                    "remark": _asText(cell("remark")),
                    "source": {
                        "kind": "hetero_xlsx",
                        "sheet": ws.title,
                        "row": row,
                        "cell": f"{col_letter}{row}",
                    },
                    "has_image": bool(images.get(row)),
                    "image_bytes": images.get(row),
                    "issues": issue_codes,
                    "excluded": False,
                }
            )

        if not items:
            raise BomSmartExtractError("BOM_IMPORT_EMPTY", "未解析到 BOM 明细")

        preview = _empty_preview()
        preview["header"]["title"] = _asText(ws.cell(1, 1).value)[:200]
        preview["items"] = items
        preview["column_map"] = {
            k: get_column_letter(v + 1) for k, v in column_map.items()
        }
        preview["issues"] = issues
        if quantity_kind == "unknown":
            preview["issues"].append("数量口径未确认（单件用量或采购总数）")
        preview["source_meta"] = {
            "header_row": header_row,
            "quantity_kind": quantity_kind,
            "sheet": ws.title,
        }
        return preview, gemini_calls, "hetero_xlsx"
    finally:
        try:
            wb.close()
            wb_values.close()
        except Exception:
            pass


def _pdfHasText(file_bytes: bytes) -> tuple[bool, int, list[dict]]:
    """Return (has_enough_text, page_count, page_texts)."""
    try:
        import pdfplumber
    except ImportError as exc:
        raise BomSmartExtractError(
            "BOM_SMART_PDF_DEP", "缺少 pdfplumber 依赖，无法解析 PDF"
        ) from exc

    pages = []
    with pdfplumber.open(BytesIO(file_bytes)) as pdf:
        page_count = len(pdf.pages)
        if page_count > MAX_PDF_PAGES:
            raise BomSmartExtractError(
                "BOM_SMART_PDF_TOO_MANY_PAGES",
                f"PDF 页数过多，上限 {MAX_PDF_PAGES} 页",
            )
        text_chars = 0
        for i, page in enumerate(pdf.pages, start=1):
            text = page.extract_text() or ""
            tables = page.extract_tables() or []
            text_chars += len(text.strip())
            pages.append(
                {
                    "page": i,
                    "text": text[:8000],
                    "tables": tables[:20],
                }
            )
    return text_chars >= 80, page_count, pages


def _renderPdfPages(file_bytes: bytes, page_indexes: list[int]) -> list[bytes]:
    try:
        import pypdfium2 as pdfium
    except ImportError as exc:
        raise BomSmartExtractError(
            "BOM_SMART_PDF_DEP", "缺少 pypdfium2 依赖，无法渲染扫描 PDF"
        ) from exc

    images = []
    pdf = pdfium.PdfDocument(file_bytes)
    try:
        for idx in page_indexes:
            if idx < 0 or idx >= len(pdf):
                continue
            page = pdf[idx]
            # scale ~150 dpi
            bitmap = page.render(scale=2)
            pil = bitmap.to_pil()
            buf = BytesIO()
            pil.convert("RGB").save(buf, format="JPEG", quality=75)
            images.append(buf.getvalue())
    finally:
        pdf.close()
    return images


def extractPdf(file_bytes: bytes, *, user_id: int | None = None) -> tuple[dict, int, str]:
    if len(file_bytes) > MAX_IMPORT_BYTES:
        raise BomSmartExtractError(
            "BOM_IMPORT_TOO_LARGE",
            f"文件过大，上限 {MAX_IMPORT_BYTES // (1024 * 1024)}MB",
        )
    has_text, page_count, pages = _pdfHasText(file_bytes)
    gemini_calls = 0

    if has_text:
        # Prefer local tables; AI only for mapping if needed
        items = []
        issues = []
        for page in pages:
            for table in page.get("tables") or []:
                if not table or len(table) < 2:
                    continue
                headers = [_asText(c) for c in (table[0] or [])]
                col_map = _guessColumnMap(headers)
                if "part_name" not in col_map:
                    continue
                for row in table[1:]:
                    row = row or []
                    def at(field):
                        idx = col_map.get(field)
                        if idx is None or idx >= len(row):
                            return ""
                        return _asText(row[idx])

                    part = at("part_name")
                    if not part or "合计" in part:
                        continue
                    qty = _dec(at("quantity"))
                    price = _dec(at("unit_price"))
                    price_missing = "unit_price" not in col_map or not at("unit_price")
                    items.append(
                        {
                            "line_no": len(items) + 1,
                            "row_type": "item",
                            "seq_no": at("seq_no")[:16],
                            "group_label": "",
                            "level": 0,
                            "part_name": part[:200],
                            "description": at("description"),
                            "ref_no": "",
                            "type1": "",
                            "type_note": "",
                            "official_vendor": at("official_vendor")[:200],
                            "quantity": str(qty if qty is not None else "0"),
                            "unit_price": str(price if price is not None else "0"),
                            "price_missing": price_missing,
                            "vendor_name": at("vendor_name")[:200],
                            "vendor_contact": "",
                            "vendor_phone": "",
                            "remark": at("remark"),
                            "source": {
                                "kind": "text_pdf",
                                "page": page["page"],
                            },
                            "has_image": False,
                            "image_bytes": None,
                            "issues": ["price_missing"] if price_missing else [],
                            "excluded": False,
                        }
                    )
        source_kind = "text_pdf"
        if not items:
            # fall back to AI on text
            prompt = (
                "Extract BOM/parts list rows from this PDF text. Return JSON: "
                "{\"items\":[{\"part_name\":\"\",\"description\":\"\",\"quantity\":\"\","
                "\"unit_price\":\"\",\"vendor_name\":\"\",\"remark\":\"\",\"page\":1,"
                "\"row_type\":\"item|group|product\",\"price_missing\":false}],"
                "\"issues\":[]} . Use empty string when unknown. "
                f"Pages: {json.dumps([{ 'page': p['page'], 'text': p['text'][:2500]} for p in pages[:10]], ensure_ascii=False)}"
            )
            ai, n = _geminiJson(prompt, user_id=user_id)
            gemini_calls += n
            for row in ai.get("items") or []:
                items.append(
                    {
                        "line_no": len(items) + 1,
                        "row_type": row.get("row_type") or "item",
                        "seq_no": "",
                        "group_label": "",
                        "level": 0,
                        "part_name": _asText(row.get("part_name"))[:200],
                        "description": _asText(row.get("description")),
                        "ref_no": "",
                        "type1": "",
                        "type_note": "",
                        "official_vendor": "",
                        "quantity": str(_dec(row.get("quantity")) or "0"),
                        "unit_price": str(_dec(row.get("unit_price")) or "0"),
                        "price_missing": bool(row.get("price_missing")),
                        "vendor_name": _asText(row.get("vendor_name"))[:200],
                        "vendor_contact": "",
                        "vendor_phone": "",
                        "remark": _asText(row.get("remark")),
                        "source": {"kind": "text_pdf", "page": row.get("page") or 1},
                        "has_image": False,
                        "image_bytes": None,
                        "issues": ["ai_text_extract"],
                        "excluded": False,
                    }
                )
            issues.extend(list(ai.get("issues") or []))
    else:
        source_kind = "scan_pdf"
        # Render up to first 6 pages for vision
        indexes = list(range(min(page_count, 6)))
        images = _renderPdfPages(file_bytes, indexes)
        items = []
        issues = ["扫描件识别，请核对模糊数字与产品归属"]
        for i, img_bytes in enumerate(images):
            if gemini_calls >= MAX_GEMINI_CALLS:
                issues.append("已达 AI 调用上限，后续页未识别")
                break
            prompt = (
                "This is a scanned BOM/parts page image. Extract rows as JSON: "
                "{\"items\":[{\"part_name\":\"\",\"description\":\"\",\"quantity\":\"\","
                "\"unit_price\":\"\",\"vendor_name\":\"\",\"remark\":\"\","
                "\"row_type\":\"item|group|product\",\"price_missing\":false,"
                "\"uncertain\":false}],\"issues\":[]}. "
                "Mark uncertain=true when digits are blurry. Do not invent prices."
            )
            ai, n = _geminiJson(
                prompt,
                parts=[{"mime_type": "image/jpeg", "data": img_bytes}],
                user_id=user_id,
            )
            gemini_calls += n
            for row in ai.get("items") or []:
                uncertain = bool(row.get("uncertain"))
                row_issues = []
                if uncertain:
                    row_issues.append("uncertain_ocr")
                if row.get("price_missing"):
                    row_issues.append("price_missing")
                items.append(
                    {
                        "line_no": len(items) + 1,
                        "row_type": row.get("row_type") or "item",
                        "seq_no": "",
                        "group_label": "",
                        "level": 0,
                        "part_name": _asText(row.get("part_name"))[:200],
                        "description": _asText(row.get("description")),
                        "ref_no": "",
                        "type1": "",
                        "type_note": "",
                        "official_vendor": "",
                        "quantity": str(_dec(row.get("quantity")) or "0"),
                        "unit_price": str(_dec(row.get("unit_price")) or "0"),
                        "price_missing": bool(row.get("price_missing")),
                        "vendor_name": _asText(row.get("vendor_name"))[:200],
                        "vendor_contact": "",
                        "vendor_phone": "",
                        "remark": _asText(row.get("remark")),
                        "source": {"kind": "scan_pdf", "page": indexes[i] + 1},
                        "has_image": False,
                        "image_bytes": None,
                        "issues": row_issues,
                        "excluded": False,
                    }
                )
            issues.extend(list(ai.get("issues") or []))

        # Detect mixed: some pages text some not
        if has_text is False and any((p.get("text") or "").strip() for p in pages):
            source_kind = "mixed_pdf"

    if not items:
        raise BomSmartExtractError("BOM_IMPORT_EMPTY", "未从 PDF 解析到 BOM 明细")

    preview = _empty_preview()
    preview["items"] = items
    preview["issues"] = issues
    preview["source_meta"] = {"page_count": page_count, "has_text": has_text}
    return preview, gemini_calls, source_kind


def extractBomSmartPreview(
    *, file_bytes: bytes, filename: str, user_id: int | None = None
) -> tuple[dict, int, str]:
    name = (filename or "").lower()
    if len(file_bytes) > MAX_IMPORT_BYTES:
        raise BomSmartExtractError(
            "BOM_IMPORT_TOO_LARGE",
            f"文件过大，上限 {MAX_IMPORT_BYTES // (1024 * 1024)}MB",
        )
    if name.endswith(".xlsx"):
        kind = detectBomWorkbookKind(file_bytes)
        if kind == "standard":
            parsed = parseBomWorkbook(file_bytes)
            return _standardPreviewFromParsed(parsed), 0, "standard_xlsx"
        return extractHeteroXlsx(file_bytes, user_id=user_id)
    if name.endswith(".pdf"):
        return extractPdf(file_bytes, user_id=user_id)
    raise BomSmartExtractError(
        "BOM_SMART_UNSUPPORTED", "仅支持 .xlsx 或 .pdf 文件"
    )
