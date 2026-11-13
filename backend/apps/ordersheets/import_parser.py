"""Parse system-template Ordersheet xlsx back into structured header + items."""
from __future__ import annotations

import logging
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO

from openpyxl import load_workbook
from openpyxl.utils.cell import coordinate_to_tuple
from openpyxl.utils.exceptions import InvalidFileException

from apps.ordersheets.document_builder import FIRST_DATA_ROW

logger = logging.getLogger(__name__)

MAX_IMPORT_BYTES = 10 * 1024 * 1024
MAX_ITEM_ROWS = 500
IMAGE_COL = 4  # column D
IMAGE_MIN_BYTES = 256
IMAGE_MAX_BYTES = 5 * 1024 * 1024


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
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"):
        try:
            return datetime.strptime(text[:10], fmt).date()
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


def _rowHasContent(ws, row: int) -> bool:
    for col in ("A", "B", "E", "F", "G", "H"):
        if _asText(_cellValue(ws, f"{col}{row}")):
            return True
    return False


def _extractImagesByRow(ws) -> dict[int, bytes]:
    """Map Excel 1-based row -> image bytes (prefer column D)."""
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

    chosen: dict[int, bytes] = {}
    for row, candidates in by_row.items():
        preferred = [blob for col, blob in candidates if col == IMAGE_COL]
        chosen[row] = preferred[0] if preferred else candidates[0][1]
    return chosen


def parseOrdersheetWorkbook(file_bytes: bytes) -> dict:
    """
    Return {
      "header": {...},
      "items": [{"line_no", "description", "model_no", "quantity",
                 "spare_quantity", "note_link", "image_bytes"|None}, ...],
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
            "无法打开 Excel，请使用本系统生成的 Ordersheet 模板",
        ) from exc
    except Exception as exc:
        raise OrdersheetImportError(
            "ORDERSHEET_IMPORT_INVALID_TEMPLATE",
            "无法打开 Excel，请使用本系统生成的 Ordersheet 模板",
        ) from exc

    try:
        ws = wb.active
        if ws is None:
            raise OrdersheetImportError(
                "ORDERSHEET_IMPORT_INVALID_TEMPLATE",
                "工作簿没有可用工作表",
            )

        header = {
            "customer_display": _asText(_cellValue(ws, "D2"))[:300],
            "order_date": _asDate(_cellValue(ws, "F2")),
            "export_date": _asDate(_cellValue(ws, "G2")),
            "note": _asText(_cellValue(ws, "H2"))[:500],
            "design_issue": "",
        }

        images_by_row = _extractImagesByRow(ws)
        items: list[dict] = []
        warnings: list[str] = []
        empty_streak = 0

        for offset in range(MAX_ITEM_ROWS):
            row = FIRST_DATA_ROW + offset
            if not _rowHasContent(ws, row):
                empty_streak += 1
                if empty_streak >= 2 or items:
                    break
                continue
            empty_streak = 0

            description = _asText(_cellValue(ws, f"B{row}"))[:300]
            model_no = _asText(_cellValue(ws, f"E{row}"))[:200]
            quantity = _asDecimal(_cellValue(ws, f"F{row}"))
            spare_quantity = _asDecimal(_cellValue(ws, f"G{row}"))
            note_link = _asText(_cellValue(ws, f"H{row}"))[:500]
            image_bytes = images_by_row.get(row)

            line_no = len(items) + 1
            seq_raw = _cellValue(ws, f"A{row}")
            if seq_raw not in (None, ""):
                try:
                    line_no = int(Decimal(str(seq_raw)))
                except Exception:
                    line_no = len(items) + 1

            if (
                image_bytes is None
                and images_by_row
                and (description or model_no or quantity)
            ):
                warnings.append(f"第 {row} 行图片未导入")

            items.append(
                {
                    "line_no": line_no,
                    "description": description,
                    "model_no": model_no,
                    "quantity": quantity,
                    "spare_quantity": spare_quantity,
                    "note_link": note_link,
                    "image_bytes": image_bytes,
                }
            )

        if not items:
            raise OrdersheetImportError(
                "ORDERSHEET_IMPORT_EMPTY",
                "未解析到商品明细，请确认使用本系统 Ordersheet 模板",
            )

        design_label_row = FIRST_DATA_ROW + len(items) + 1
        design_start_row = FIRST_DATA_ROW + len(items) + 2
        label = _asText(_cellValue(ws, f"A{design_label_row}"))
        if label and "design" not in label.lower() and "issue" not in label.lower():
            # soft check: still try nearby rows for design content
            for probe in range(design_label_row, design_label_row + 4):
                text = _asText(_cellValue(ws, f"A{probe}"))
                if text and "design" in text.lower():
                    design_start_row = probe + 1
                    break
        header["design_issue"] = _asText(_cellValue(ws, f"A{design_start_row}"))

        return {"header": header, "items": items, "warnings": warnings}
    finally:
        try:
            wb.close()
        except Exception:
            pass
