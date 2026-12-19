"""Parse PI xlsx (HM-26-235 / 007D) into structured header + items."""
from __future__ import annotations

import logging
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO

from openpyxl import load_workbook
from openpyxl.utils.cell import coordinate_to_tuple
from openpyxl.utils.exceptions import InvalidFileException

logger = logging.getLogger(__name__)

MAX_IMPORT_BYTES = 10 * 1024 * 1024
MAX_ITEM_ROWS = 500
IMAGE_MIN_BYTES = 256
IMAGE_MAX_BYTES = 5 * 1024 * 1024


class ProformaImportError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


def _cellValue(ws, coord: str):
    cell = ws[coord]
    if type(cell).__name__ == "MergedCell":
        row, col = coordinate_to_tuple(coord)
        for merged in ws.merged_cells.ranges:
            if merged.min_row <= row <= merged.max_row and merged.min_col <= col <= merged.max_col:
                return ws.cell(merged.min_row, merged.min_col).value
        return None
    return cell.value


def _asText(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _norm(value) -> str:
    return re.sub(r"\s+", " ", _asText(value)).lower()


def _asDate(value) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = _asText(value)
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d/%b/%Y", "%d-%b-%Y", "%y.%m.%d"):
        try:
            return datetime.strptime(text[:20], fmt).date()
        except ValueError:
            continue
    raise ProformaImportError("PI_IMPORT_INVALID_TEMPLATE", f"无法解析日期: {text}")


def _asDecimal(value, *, cell_ref: str = "", allow_formula_cache: bool = True) -> Decimal:
    if value is None or value == "":
        return Decimal("0")
    if isinstance(value, Decimal):
        return value
    if isinstance(value, (int, float)):
        return Decimal(str(value))
    text = _asText(value).replace(",", "")
    if not text:
        return Decimal("0")
    if text.startswith("="):
        raise ProformaImportError(
            "PI_IMPORT_FORMULA_NO_CACHE",
            f"{cell_ref or '价格'} 是公式且无可用数值，请先在 Excel 中打开保存后再导入",
        )
    try:
        return Decimal(text)
    except InvalidOperation as exc:
        raise ProformaImportError(
            "PI_IMPORT_INVALID_TEMPLATE",
            f"无法解析数值 {cell_ref}: {text}",
        ) from exc


def _findLabelRow(ws, *needles: str, max_row: int = 40) -> int | None:
    lowered = [n.lower() for n in needles]
    for row in range(1, max_row + 1):
        for col in range(1, 9):
            text = _norm(ws.cell(row, col).value)
            if any(n in text for n in lowered):
                return row
    return None


def _extractImagesByRow(ws, preferred_col: int) -> dict[int, list[bytes]]:
    by_row: dict[int, list[tuple[int, bytes]]] = {}
    for img in list(getattr(ws, "_images", None) or []):
        anchor = getattr(img, "anchor", None)
        from_anchor = getattr(anchor, "_from", None) if anchor is not None else None
        if from_anchor is None:
            continue
        try:
            excel_row = int(from_anchor.row) + 1
            excel_col = int(from_anchor.col) + 1
        except Exception:
            continue
        data = None
        try:
            if hasattr(img, "_data"):
                data = img._data()
        except Exception:
            continue
        if not data or len(data) < IMAGE_MIN_BYTES or len(data) > IMAGE_MAX_BYTES:
            continue
        by_row.setdefault(excel_row, []).append((excel_col, data))
    chosen: dict[int, list[bytes]] = {}
    for row, candidates in by_row.items():
        preferred = [b for c, b in candidates if c == preferred_col]
        others = [b for c, b in candidates if c != preferred_col]
        ordered = preferred + others
        if ordered:
            chosen[row] = ordered
    return chosen


def _loadWithCache(file_bytes: bytes):
    wb = load_workbook(BytesIO(file_bytes), data_only=False)
    try:
        wb_values = load_workbook(BytesIO(file_bytes), data_only=True)
    except Exception:
        wb_values = None
    return wb, wb_values


def _cachedOrRaw(ws, wv, coord: str, *, label: str):
    raw = _cellValue(ws, coord)
    if isinstance(raw, str) and raw.startswith("="):
        cached = _cellValue(wv, coord) if wv is not None else None
        if cached is None or cached == "":
            raise ProformaImportError(
                "PI_IMPORT_FORMULA_NO_CACHE",
                f"{label}({coord}) 是公式且无可用数值，请先在 Excel 中打开保存后再导入",
            )
        return cached
    return raw


def parseProformaWorkbook(file_bytes: bytes) -> dict:
    if not file_bytes:
        raise ProformaImportError("PI_IMPORT_INVALID_TEMPLATE", "文件为空")
    if len(file_bytes) > MAX_IMPORT_BYTES:
        raise ProformaImportError(
            "PI_IMPORT_TOO_LARGE",
            f"文件过大，上限 {MAX_IMPORT_BYTES // (1024 * 1024)}MB",
        )
    try:
        wb, wb_values = _loadWithCache(file_bytes)
    except InvalidFileException as exc:
        raise ProformaImportError(
            "PI_IMPORT_INVALID_TEMPLATE", "无法打开 Excel"
        ) from exc
    except Exception as exc:
        raise ProformaImportError(
            "PI_IMPORT_INVALID_TEMPLATE", "无法打开 Excel"
        ) from exc

    try:
        ws = wb.active
        wv = wb_values[ws.title] if wb_values is not None else None
        if ws is None:
            raise ProformaImportError("PI_IMPORT_INVALID_TEMPLATE", "工作簿没有可用工作表")

        pi_label_row = _findLabelRow(ws, "pi.no", "pi no", "pi.no.")
        item_label_row = _findLabelRow(ws, "item no")
        if pi_label_row is None or item_label_row is None:
            raise ProformaImportError(
                "PI_IMPORT_INVALID_TEMPLATE",
                "无法识别 PI 模板（缺少 PI.No. 或 Item No.）",
            )

        # HM: C8; 007D often C7
        pi_no = _asText(_cellValue(ws, f"C{pi_label_row}"))
        issue_date = _asDate(_cellValue(ws, f"C{pi_label_row + 1}"))
        customer_name = _asText(_cellValue(ws, f"C{pi_label_row + 2}"))
        tel_fax = _asText(_cellValue(ws, f"C{pi_label_row + 3}"))
        address = _asText(_cellValue(ws, f"C{pi_label_row + 4}"))

        file_order_no = _asText(_cellValue(ws, f"F{pi_label_row}"))
        side_schedule_note = _asText(_cellValue(ws, f"F{pi_label_row + 2}"))
        side_owner_note = _asText(_cellValue(ws, f"F{pi_label_row + 3}"))
        side_payment_note = _asText(_cellValue(ws, f"F{pi_label_row + 4}"))
        side_shipping_note = _asText(_cellValue(ws, f"H{pi_label_row + 1}"))

        offer_row = _findLabelRow(ws, "offering you", "we take")
        offer_note = _asText(_cellValue(ws, f"A{offer_row}")) if offer_row else ""

        rate_row = _findLabelRow(ws, "적용환율", "exchange")
        exchange_rate = None
        if rate_row:
            exchange_rate = _asDecimal(
                _cachedOrRaw(ws, wv, f"H{rate_row}", label="汇率"),
                cell_ref=f"H{rate_row}",
            )

        first_data_row = item_label_row + 2
        # Some templates put Model sub-header on item_label_row+1
        if _norm(_cellValue(ws, f"B{item_label_row + 1}")) in ("model", "description"):
            first_data_row = item_label_row + 2
        else:
            first_data_row = item_label_row + 1

        images_by_row = _extractImagesByRow(ws, preferred_col=4)
        items = []
        warnings = []
        empty_streak = 0
        for offset in range(MAX_ITEM_ROWS):
            row = first_data_row + offset
            a_text = _asText(_cellValue(ws, f"A{row}"))
            b_text = _asText(_cellValue(ws, f"B{row}"))
            if "total" in a_text.lower() or "total" in b_text.lower():
                break
            if not a_text and not b_text and not _asText(_cellValue(ws, f"E{row}")):
                empty_streak += 1
                if empty_streak >= 2 or items:
                    break
                continue
            empty_streak = 0

            qty = _asDecimal(
                _cachedOrRaw(ws, wv, f"E{row}", label=f"数量 E{row}"),
                cell_ref=f"E{row}",
            )
            unit_price = _asDecimal(
                _cachedOrRaw(ws, wv, f"F{row}", label=f"单价 F{row}"),
                cell_ref=f"F{row}",
            )
            real_price = _asDecimal(
                _cachedOrRaw(ws, wv, f"I{row}", label=f"成本 I{row}"),
                cell_ref=f"I{row}",
            )
            image_list = images_by_row.get(row) or []
            picture_text = _asText(_cellValue(ws, f"D{row}"))[:500]
            if image_list:
                picture_text = picture_text  # keep any text alongside
            items.append(
                {
                    "source_line_no": a_text[:32],
                    "model_name": b_text[:200],
                    "quantity": qty,
                    "unit_price": unit_price,
                    "real_price": real_price,
                    "remark": _asText(_cellValue(ws, f"H{row}")),
                    "picture_text": picture_text,
                    "image_bytes": image_list[0] if image_list else None,
                    "extra_image_bytes": image_list[1:] if len(image_list) > 1 else [],
                }
            )

        if not items:
            raise ProformaImportError("PI_IMPORT_EMPTY", "未解析到商品明细")

        # 合计行在 A 列（Total(￥)），勿用裸 "total"——会误命中表头 G 列 Total(CNY)
        total_row = _findLabelRow(ws, "total(￥)", "total(¥)")
        order_amount_krw = None
        freight_note = ""
        freight_amount = None
        amount_row = _findLabelRow(ws, "발주금액")
        # 运费行紧跟发注金额；勿用裸「운송료」——会误命中「마진율(운송료 포함)」
        freight_row = None
        if amount_row:
            freight_row = amount_row + 1
        else:
            freight_row = _findLabelRow(ws, "관세 예상", "운송료  및")
        if amount_row:
            order_amount_krw = _asDecimal(
                _cachedOrRaw(ws, wv, f"H{amount_row}", label="发注金额"),
                cell_ref=f"H{amount_row}",
            )
        elif total_row:
            order_amount_krw = _asDecimal(
                _cachedOrRaw(ws, wv, f"H{total_row + 1}", label="发注金额"),
                cell_ref=f"H{total_row + 1}",
            )
            if freight_row is None:
                freight_row = total_row + 2
        if freight_row:
            freight_note = _asText(_cellValue(ws, f"G{freight_row}"))[:200]
            freight_raw = _cellValue(ws, f"H{freight_row}")
            if freight_raw not in (None, ""):
                try:
                    freight_amount = _asDecimal(
                        _cachedOrRaw(ws, wv, f"H{freight_row}", label="运费"),
                        cell_ref=f"H{freight_row}",
                    )
                except ProformaImportError as exc:
                    if exc.code == "PI_IMPORT_FORMULA_NO_CACHE":
                        warnings.append(f"运费 H{freight_row} 为公式且无缓存，已跳过")
                    else:
                        raise

        payment_row = _findLabelRow(ws, "payment terms")
        remark_row = _findLabelRow(ws, "2. remark", "remark")
        payment_terms = _asText(_cellValue(ws, f"A{payment_row}")) if payment_row else ""
        remark = _asText(_cellValue(ws, f"A{remark_row}")) if remark_row else ""
        if remark.lower().startswith("2. remark"):
            remark = remark.split(":", 1)[-1].strip()

        phone = ""
        fax = ""
        if "TEL" in tel_fax.upper():
            m = re.search(r"TEL\s*:?\s*([^F]+)", tel_fax, re.I)
            if m:
                phone = m.group(1).strip()
            m = re.search(r"FAX\s*:?\s*(.+)", tel_fax, re.I)
            if m:
                fax = m.group(1).strip()
        else:
            phone = tel_fax

        contact = ""
        if "/ (ATTN" in customer_name.upper() or "ATTN" in customer_name.upper():
            parts = re.split(r"/\s*\(ATTN[^)]*\)\s*", customer_name, flags=re.I)
            if len(parts) >= 2:
                customer_name = parts[0].strip(" /")
                contact = parts[-1].strip()

        header = {
            "pi_no": pi_no[:64],
            "issue_date": issue_date,
            "customer_name": customer_name[:200],
            "customer_contact": contact[:100],
            "customer_phone": phone[:50],
            "customer_fax": fax[:50],
            "customer_address": address,
            "offer_note": offer_note,
            "payment_terms": payment_terms,
            "remark": remark,
            "exchange_rate": exchange_rate,
            "order_amount_krw": order_amount_krw,
            "freight_note": freight_note,
            "freight_amount": freight_amount,
            "side_schedule_note": side_schedule_note[:200],
            "side_owner_note": side_owner_note[:200],
            "side_payment_note": side_payment_note[:200],
            "side_shipping_note": side_shipping_note,
        }
        return {
            "header": header,
            "file_order_no": file_order_no,
            "items": items,
            "warnings": warnings,
        }
    finally:
        try:
            wb.close()
        except Exception:
            pass
        if wb_values is not None:
            try:
                wb_values.close()
            except Exception:
                pass
