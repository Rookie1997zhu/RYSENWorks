"""Parse Ordersheet xlsx (legacy / 007D / HM-26-235) into structured header + items."""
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

# Layouts:
# - legacy: first data row 5, image col D, desc B:C, model E, note H:I merged
# - v2_hm: first data row 6, image col C, spec D:E, note H, hs I
# - v2_007d: like v2_hm but H:I may merge; header I2 may be sheet-level HSCODE


class OrdersheetImportError(Exception):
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
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%m-%d-%y", "%y.%m.%d"):
        try:
            return datetime.strptime(text[:10] if len(text) >= 8 else text, fmt).date()
        except ValueError:
            continue
    raise OrdersheetImportError(
        "ORDERSHEET_IMPORT_INVALID_TEMPLATE",
        f"无法解析日期: {text}",
    )


def _asDecimal(value) -> Decimal:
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
        raise OrdersheetImportError(
            "ORDERSHEET_IMPORT_INVALID_TEMPLATE",
            "数量列含公式，请先改为数值后再导入",
        )
    try:
        return Decimal(text)
    except InvalidOperation as exc:
        raise OrdersheetImportError(
            "ORDERSHEET_IMPORT_INVALID_TEMPLATE",
            f"无法解析数量: {text}",
        ) from exc


def _normHeader(value) -> str:
    return re.sub(r"\s+", " ", _asText(value)).lower()


def detectOrdersheetLayout(ws) -> str:
    """Return 'v2_hm' | 'v2_007d' | 'legacy'."""
    a1 = _normHeader(_cellValue(ws, "A1"))
    c1 = _normHeader(_cellValue(ws, "C1"))
    b5 = _normHeader(_cellValue(ws, "B5"))
    c5 = _normHeader(_cellValue(ws, "C5"))
    d4 = _normHeader(_cellValue(ws, "D4"))
    i1 = _normHeader(_cellValue(ws, "I1"))
    h1 = _normHeader(_cellValue(ws, "H1"))

    if "order sheet" in a1 or "customer" in c1 or "specification" in d4:
        if "hscode" in i1.replace(" ", "") or "hs code" in i1 or "hs_code" in i1:
            return "v2_007d"
        if "export" in h1 or "note" in i1 or c5 == "picture" or b5 == "description":
            return "v2_hm"
        return "v2_hm"
    return "legacy"


def _extractImagesByRow(ws, preferred_col: int) -> dict[int, list[bytes]]:
    """Map Excel 1-based row -> ordered image bytes (preferred column first)."""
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
            logger.debug("ordersheet import: read image bytes failed", exc_info=True)
            continue
        if not data or len(data) < IMAGE_MIN_BYTES or len(data) > IMAGE_MAX_BYTES:
            continue
        by_row.setdefault(excel_row, []).append((excel_col, data))

    chosen: dict[int, list[bytes]] = {}
    for row, candidates in by_row.items():
        preferred = [blob for col, blob in candidates if col == preferred_col]
        others = [blob for col, blob in candidates if col != preferred_col]
        ordered = preferred + others
        if ordered:
            chosen[row] = ordered
    return chosen


def _pictureText(ws, row: int, image_col: int, has_images: bool) -> str:
    text = _asText(_cellValue(ws, f"{chr(64 + image_col)}{row}"))
    if has_images and not text:
        return ""
    return text[:500]


def _rowHasContent(ws, row: int, cols: tuple[str, ...]) -> bool:
    for col in cols:
        if _asText(_cellValue(ws, f"{col}{row}")):
            return True
    return False


def _findDesignIssue(ws, start_row: int) -> str:
    for probe in range(start_row, start_row + 8):
        text = _asText(_cellValue(ws, f"A{probe}"))
        lower = text.lower()
        if "design" in lower or "change design" in lower:
            return _asText(_cellValue(ws, f"A{probe + 1}"))
    return _asText(_cellValue(ws, f"A{start_row + 1}"))


def parseOrdersheetWorkbook(file_bytes: bytes) -> dict:
    """
    Return {
      "layout": str,
      "header": {...},
      "file_order_no": str,
      "items": [...],
      "warnings": [str, ...],
    }
    """
    if not file_bytes:
        raise OrdersheetImportError("ORDERSHEET_IMPORT_INVALID_TEMPLATE", "文件为空")
    if len(file_bytes) > MAX_IMPORT_BYTES:
        raise OrdersheetImportError(
            "ORDERSHEET_IMPORT_TOO_LARGE",
            f"文件过大，上限 {MAX_IMPORT_BYTES // (1024 * 1024)}MB",
        )

    try:
        wb = load_workbook(BytesIO(file_bytes), data_only=False)
    except InvalidFileException as exc:
        raise OrdersheetImportError(
            "ORDERSHEET_IMPORT_INVALID_TEMPLATE",
            "无法打开 Excel，请使用 Ordersheet 模板",
        ) from exc
    except Exception as exc:
        raise OrdersheetImportError(
            "ORDERSHEET_IMPORT_INVALID_TEMPLATE",
            "无法打开 Excel，请使用 Ordersheet 模板",
        ) from exc

    try:
        ws = wb.active
        if ws is None:
            raise OrdersheetImportError(
                "ORDERSHEET_IMPORT_INVALID_TEMPLATE",
                "工作簿没有可用工作表",
            )

        layout = detectOrdersheetLayout(ws)
        warnings: list[str] = []

        if layout in ("v2_hm", "v2_007d"):
            first_data_row = 6
            image_col = 3  # C
            header = {
                "customer_display": _asText(_cellValue(ws, "A2"))[:300],
                "end_customer_display": _asText(_cellValue(ws, "C2"))[:300],
                "order_date": _asDate(_cellValue(ws, "F2")),
                "export_date": _asDate(_cellValue(ws, "G2")),
                "export_method": _asText(_cellValue(ws, "H2"))[:200],
                "note": _asText(_cellValue(ws, "I2"))[:500],
                "design_issue": "",
            }
            file_order_no = _asText(_cellValue(ws, "D2"))
            sheet_hs = ""
            if layout == "v2_007d":
                # Some 007D samples put HSCODE in I1 label / I2 value
                i2 = _asText(_cellValue(ws, "I2"))
                if re.search(r"\d", i2) and ("." in i2 or "-" in i2):
                    sheet_hs = i2[:50]
                    header["note"] = _asText(_cellValue(ws, "H2"))[:500]
                    header["export_method"] = ""
            content_cols = ("A", "B", "D", "F", "G", "H", "I")
        else:
            first_data_row = 5
            image_col = 4  # D
            header = {
                "customer_display": _asText(_cellValue(ws, "D2"))[:300],
                "end_customer_display": "",
                "order_date": _asDate(_cellValue(ws, "F2")),
                "export_date": _asDate(_cellValue(ws, "G2")),
                "export_method": "",
                "note": _asText(_cellValue(ws, "H2"))[:500],
                "design_issue": "",
            }
            file_order_no = _asText(_cellValue(ws, "E2"))
            sheet_hs = ""
            content_cols = ("A", "B", "E", "F", "G", "H")

        images_by_row = _extractImagesByRow(ws, image_col)
        items: list[dict] = []
        empty_streak = 0

        for offset in range(MAX_ITEM_ROWS):
            row = first_data_row + offset
            if not _rowHasContent(ws, row, content_cols):
                empty_streak += 1
                if empty_streak >= 2 or items:
                    break
                continue
            # Skip total / design separator rows
            a_text = _asText(_cellValue(ws, f"A{row}")).lower()
            if "design" in a_text or "change design" in a_text:
                break
            g_text = _asText(_cellValue(ws, f"G{row}"))
            if g_text.startswith("=") and not _asText(_cellValue(ws, f"B{row}")):
                continue
            empty_streak = 0

            if layout in ("v2_hm", "v2_007d"):
                description = _asText(_cellValue(ws, f"B{row}"))[:300]
                model_no = _asText(_cellValue(ws, f"D{row}"))[:200]
                if not model_no:
                    model_no = _asText(_cellValue(ws, f"E{row}"))[:200]
                note_link = _asText(_cellValue(ws, f"H{row}"))[:500]
                hs_code = _asText(_cellValue(ws, f"I{row}"))[:50]
                if not hs_code and sheet_hs:
                    hs_code = sheet_hs
            else:
                description = _asText(_cellValue(ws, f"B{row}"))[:300]
                model_no = _asText(_cellValue(ws, f"E{row}"))[:200]
                note_link = _asText(_cellValue(ws, f"H{row}"))[:500]
                hs_code = ""

            quantity = _asDecimal(_cellValue(ws, f"F{row}"))
            spare_quantity = _asDecimal(_cellValue(ws, f"G{row}"))
            image_list = images_by_row.get(row) or []
            picture_text = _pictureText(ws, row, image_col, bool(image_list))

            line_no = len(items) + 1
            seq_raw = _cellValue(ws, f"A{row}")
            if seq_raw not in (None, ""):
                try:
                    line_no = int(Decimal(str(seq_raw)))
                except Exception:
                    line_no = len(items) + 1

            if not image_list and images_by_row and (description or model_no or quantity):
                warnings.append(f"第 {row} 行图片未导入")

            items.append(
                {
                    "line_no": line_no,
                    "description": description,
                    "model_no": model_no,
                    "quantity": quantity,
                    "spare_quantity": spare_quantity,
                    "note_link": note_link,
                    "hs_code": hs_code,
                    "picture_text": picture_text,
                    "image_bytes": image_list[0] if image_list else None,
                    "extra_image_bytes": image_list[1:] if len(image_list) > 1 else [],
                }
            )

        if not items:
            raise OrdersheetImportError(
                "ORDERSHEET_IMPORT_EMPTY",
                "未解析到商品明细，请确认使用 Ordersheet 模板",
            )

        header["design_issue"] = _findDesignIssue(ws, first_data_row + len(items))
        return {
            "layout": layout,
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
