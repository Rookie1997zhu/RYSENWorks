"""Parse new-format BOM xlsx into header + items."""
from __future__ import annotations

import logging
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

logger = logging.getLogger(__name__)

MAX_IMPORT_BYTES = 12 * 1024 * 1024
MAX_ITEM_ROWS = 2000
IMAGE_MIN_BYTES = 256
IMAGE_MAX_BYTES = 5 * 1024 * 1024
FIRST_DATA_ROW = 4
HEADER_ROW = 3

# HM-26-235 / new template: row 3 headers (1-indexed columns)
STANDARD_HEADERS = {
    6: ("part", "品名"),
    7: ("parameter", "spec", "规格", "参数", "description"),
    13: ("q'ty", "qty", "数量", "数量(pcs)"),
    14: ("unit price", "单价", "price"),
}


class BomImportError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


def _headerMatches(value: str, aliases: tuple[str, ...]) -> bool:
    text = (value or "").strip().lower().replace("\n", " ")
    if not text:
        return False
    return any(alias in text for alias in aliases)


def isStandardBomHeader(ws) -> bool:
    """True only when key columns match the official BOM template."""
    for col, aliases in STANDARD_HEADERS.items():
        if not _headerMatches(_asText(ws.cell(HEADER_ROW, col).value), aliases):
            return False
    return True


def detectBomWorkbookKind(file_bytes: bytes) -> str:
    """Return 'standard' or 'heterogeneous' for xlsx bytes."""
    if not file_bytes:
        raise BomImportError("BOM_IMPORT_INVALID_TEMPLATE", "文件为空")
    if len(file_bytes) > MAX_IMPORT_BYTES:
        raise BomImportError(
            "BOM_IMPORT_TOO_LARGE",
            f"文件过大，上限 {MAX_IMPORT_BYTES // (1024 * 1024)}MB",
        )
    try:
        wb = load_workbook(BytesIO(file_bytes), data_only=False, read_only=True)
    except InvalidFileException as exc:
        raise BomImportError("BOM_IMPORT_INVALID_TEMPLATE", "无法打开 Excel") from exc
    except Exception as exc:
        raise BomImportError("BOM_IMPORT_INVALID_TEMPLATE", "无法打开 Excel") from exc
    try:
        ws = wb.active
        return "standard" if isStandardBomHeader(ws) else "heterogeneous"
    finally:
        try:
            wb.close()
        except Exception:
            pass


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
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"):
        try:
            return datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
    return None


def _isSelfFormula(text: str) -> bool:
    if not text.startswith("="):
        return False
    return not re.search(r"[A-Za-z]+\d+", text)


def _parseNumeric(raw, cached, *, cell_ref: str, warnings: list) -> tuple[Decimal, str]:
    """Return (value, formula_or_empty). Cross-row formulas become cached numbers."""
    if raw is None or raw == "":
        return Decimal("0"), ""
    if isinstance(raw, str) and raw.startswith("="):
        formula = raw.strip()
        if "#REF!" in formula.upper():
            warnings.append(f"{cell_ref} 含无效引用，已置空")
            return Decimal("0"), ""
        if _isSelfFormula(formula):
            # still try evaluate via cached if present, but keep formula
            if cached not in (None, ""):
                try:
                    return Decimal(str(cached)), formula
                except InvalidOperation:
                    return Decimal("0"), formula
            return Decimal("0"), formula
        # cross-row formula -> use cached value
        warnings.append(f"{cell_ref} 引用其他行公式，已保存计算值")
        if cached in (None, ""):
            warnings.append(f"{cell_ref} 无缓存数值，已置 0")
            return Decimal("0"), ""
        try:
            return Decimal(str(cached)), ""
        except InvalidOperation:
            return Decimal("0"), ""
    if isinstance(raw, (int, float, Decimal)):
        return Decimal(str(raw)), ""
    text = _asText(raw).replace(",", "")
    try:
        return Decimal(text or "0"), ""
    except InvalidOperation:
        warnings.append(f"{cell_ref} 无法解析数值")
        return Decimal("0"), ""


def _levelFromRow(ws, row: int) -> int:
    for level, col in ((1, 3), (2, 4), (3, 5)):
        if ws.cell(row, col).value not in (None, ""):
            return level
    return 0


def _extractImagesByRow(ws) -> dict[int, bytes]:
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
        try:
            data = img._data() if hasattr(img, "_data") else None
        except Exception:
            continue
        if not data or len(data) < IMAGE_MIN_BYTES or len(data) > IMAGE_MAX_BYTES:
            continue
        by_row.setdefault(excel_row, []).append((excel_col, data))
    chosen = {}
    for row, candidates in by_row.items():
        preferred = [b for c, b in candidates if c == 8]
        chosen[row] = preferred[0] if preferred else candidates[0][1]
    return chosen


def parseBomWorkbook(file_bytes: bytes) -> dict:
    if not file_bytes:
        raise BomImportError("BOM_IMPORT_INVALID_TEMPLATE", "文件为空")
    if len(file_bytes) > MAX_IMPORT_BYTES:
        raise BomImportError(
            "BOM_IMPORT_TOO_LARGE",
            f"文件过大，上限 {MAX_IMPORT_BYTES // (1024 * 1024)}MB",
        )
    try:
        wb = load_workbook(BytesIO(file_bytes), data_only=False)
        wb_values = load_workbook(BytesIO(file_bytes), data_only=True)
    except InvalidFileException as exc:
        raise BomImportError("BOM_IMPORT_INVALID_TEMPLATE", "无法打开 Excel") from exc
    except Exception as exc:
        raise BomImportError("BOM_IMPORT_INVALID_TEMPLATE", "无法打开 Excel") from exc

    try:
        ws = wb.active
        wv = wb_values[ws.title]
        if not isStandardBomHeader(ws):
            raise BomImportError(
                "BOM_IMPORT_NONSTANDARD",
                "表格格式与标准 BOM 模板不一致，请使用智能导入",
            )

        header = {
            "title": _asText(ws["A1"].value)[:200],
            "version": _asText(ws["I2"].value)[:32] or "V 1.0P",
            "doc_date": _asDate(ws["J2"].value),
            "author": _asText(ws["L2"].value)[:64],
        }
        images = _extractImagesByRow(ws)
        warnings: list[str] = []
        items = []
        empty_streak = 0

        for offset in range(MAX_ITEM_ROWS):
            row = FIRST_DATA_ROW + offset
            values = [ws.cell(row, c).value for c in range(1, 20)]
            if all(v in (None, "") for v in values):
                empty_streak += 1
                if empty_streak >= 3 or items:
                    break
                continue
            empty_streak = 0

            n_label = _asText(ws.cell(row, 14).value)
            if "合计" in n_label:
                continue

            part_name = _asText(ws.cell(row, 6).value)
            description = _asText(ws.cell(row, 7).value)
            group_label = _asText(ws.cell(row, 1).value)
            seq_no = _asText(ws.cell(row, 2).value)
            level = _levelFromRow(ws, row)

            # Detect product-ish row: has picture/qty but little material detail
            qty_raw = ws.cell(row, 13).value
            price_raw = ws.cell(row, 14).value
            qty_cached = wv.cell(row, 13).value
            price_cached = wv.cell(row, 14).value
            quantity, quantity_formula = _parseNumeric(
                qty_raw, qty_cached, cell_ref=f"M{row}", warnings=warnings
            )
            unit_price, unit_price_formula = _parseNumeric(
                price_raw, price_cached, cell_ref=f"N{row}", warnings=warnings
            )

            row_type = "item"
            # Group/subassembly title: level set, no qty/price, description in G
            if (
                level
                and not part_name
                and description
                and quantity == 0
                and unit_price == 0
            ):
                row_type = "group"
                part_name = description
            elif (
                part_name
                and not seq_no
                and quantity != 0
                and unit_price == 0
                and not _asText(ws.cell(row, 16).value)
            ):
                # Heuristic product row
                row_type = "product"

            items.append(
                {
                    "row_type": row_type,
                    "seq_no": seq_no[:16],
                    "group_label": group_label[:64],
                    "level": level,
                    "part_name": part_name[:200],
                    "description": description,
                    "ref_no": _asText(ws.cell(row, 9).value)[:100],
                    "type1": _asText(ws.cell(row, 10).value)[:100],
                    "type_note": _asText(ws.cell(row, 11).value)[:100],
                    "official_vendor": _asText(ws.cell(row, 12).value)[:200],
                    "quantity": quantity,
                    "quantity_formula": quantity_formula[:200],
                    "unit_price": unit_price,
                    "unit_price_formula": unit_price_formula[:200],
                    "vendor_name": _asText(ws.cell(row, 16).value)[:200],
                    "vendor_contact": _asText(ws.cell(row, 17).value)[:100],
                    "vendor_phone": _asText(ws.cell(row, 18).value)[:50],
                    "remark": _asText(ws.cell(row, 19).value),
                    "image_bytes": images.get(row),
                }
            )

        if not items:
            raise BomImportError("BOM_IMPORT_EMPTY", "未解析到 BOM 明细")

        return {"header": header, "items": items, "warnings": warnings}
    finally:
        try:
            wb.close()
            wb_values.close()
        except Exception:
            pass
