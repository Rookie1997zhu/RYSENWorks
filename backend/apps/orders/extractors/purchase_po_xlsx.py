"""Rule-based RYSEN Purchase Order (PO) xlsx extractor."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

logger = logging.getLogger(__name__)

MAX_FILE_BYTES = 25 * 1024 * 1024
HEADER_SCAN_ROWS = 30
MAX_DATA_ROWS = 500
MAX_SCAN_COLS = 20

STOP_ROW_PREFIXES = (
    "total amount",
    "remark:",
    "important instruction",
    "for and on behalf",
)


class PurchasePoExtractError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


@dataclass
class PurchasePoLineDraft:
    line_no: int
    product: str = ""
    description: str = ""
    attr_text: str = ""
    supplier_pn: str = ""
    unit: str = ""
    quantity: Decimal | None = None
    unit_price: Decimal | None = None
    amount: Decimal | None = None
    delivery_date: date | None = None


@dataclass
class PurchasePoDraft:
    po_no: str = ""
    supplier_name: str = ""
    effective_date: date | None = None
    currency: str = ""
    payment_term: str = ""
    pr_no: str = ""
    lines: list[PurchasePoLineDraft] = field(default_factory=list)


def _cellText(value) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, date):
        return value.isoformat()
    return str(value).strip()


def _normHeader(value) -> str:
    text = _cellText(value).lower()
    text = text.replace("\n", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _toDecimal(value) -> Decimal | None:
    if value is None or value == "":
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, (int, float)):
        return Decimal(str(value))
    text = str(value).strip().replace(",", "")
    if not text:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def _toDate(value) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text[:19], fmt).date()
        except ValueError:
            continue
    return None


def _extractLabeled(ws, labels: tuple[str, ...]) -> str:
    """Find first cell whose text starts with one of labels; return remainder or neighbor."""
    for row in ws.iter_rows(min_row=1, max_row=HEADER_SCAN_ROWS, max_col=MAX_SCAN_COLS):
        for cell in row:
            raw = _cellText(cell.value)
            if not raw:
                continue
            upper = raw.upper()
            for label in labels:
                if upper.startswith(label.upper()):
                    rest = raw[len(label) :].lstrip(" :：\t")
                    if rest:
                        return rest.strip()
                    # value may be in next non-empty cell on same row
                    for neighbor in row:
                        if neighbor.column <= cell.column:
                            continue
                        n = _cellText(neighbor.value)
                        if n:
                            return n
                    return ""
    return ""


def _extractCurrencyAndPayment(ws) -> tuple[str, str]:
    currency = ""
    payment = ""
    for row in ws.iter_rows(min_row=1, max_row=HEADER_SCAN_ROWS, max_col=MAX_SCAN_COLS):
        joined = " ".join(_cellText(c.value) for c in row if c.value is not None)
        if not joined:
            continue
        upper = joined.upper()
        if "CURRENCY:" in upper and not currency:
            m = re.search(r"CURRENCY:\s*([A-Z]{3}|RMB|CNY|USD|KRW)", upper)
            if m:
                currency = m.group(1)
        if "PAYMENT TERM:" in upper and not payment:
            m = re.search(
                r"PAYMENT TERM:\s*(.+?)(?:\s+SALES TERM:|\s{2,}|$)",
                upper,
                re.I,
            )
            if m:
                payment = m.group(1).strip(" :\t")
    return currency, payment


def _findHeaderRow(ws) -> tuple[int, dict[str, int]] | None:
    """Return 1-based row index and column map for PO item table."""
    for r in range(1, HEADER_SCAN_ROWS + 1):
        col_map: dict[str, int] = {}
        for c in range(1, MAX_SCAN_COLS + 1):
            key = _normHeader(ws.cell(r, c).value)
            if not key:
                continue
            if key == "item":
                col_map["item"] = c
            elif key == "product":
                col_map["product"] = c
            elif key == "description":
                col_map["description"] = c
            elif key in ("color", "thickness"):
                col_map["attr"] = c
            elif key in ("supplier p/n", "supplier pn", "supplier p n"):
                col_map["supplier_pn"] = c
            elif key == "unit":
                col_map["unit"] = c
            elif key == "quantity":
                col_map["quantity"] = c
            elif key == "unit price":
                col_map["unit_price"] = c
            elif key == "amount":
                col_map["amount"] = c
            elif key == "delivery date":
                col_map["delivery_date"] = c
        if "item" in col_map and "quantity" in col_map and "unit_price" in col_map:
            return r, col_map
    return None


def _isStopRow(ws, row: int) -> bool:
    first = _normHeader(ws.cell(row, 1).value)
    if not first:
        # blank first cell but maybe total elsewhere
        for c in range(1, 6):
            t = _normHeader(ws.cell(row, c).value)
            if t.startswith(STOP_ROW_PREFIXES):
                return True
        return False
    return first.startswith(STOP_ROW_PREFIXES)


def extractPurchasePoFromXlsx(path: str | Path) -> PurchasePoDraft:
    path = Path(path)
    if not path.is_file():
        raise PurchasePoExtractError("FILE_MISSING", "文件不存在")
    if path.suffix.lower() != ".xlsx":
        raise PurchasePoExtractError("UNSUPPORTED_FORMAT", "仅支持 .xlsx")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise PurchasePoExtractError("FILE_TOO_LARGE", "文件过大")

    try:
        wb = load_workbook(path, data_only=True, read_only=True)
    except InvalidFileException as exc:
        raise PurchasePoExtractError("INVALID_XLSX", "无法打开 xlsx") from exc

    try:
        ws = wb.active
        draft = PurchasePoDraft()
        draft.po_no = _extractLabeled(ws, ("P.O. No:", "P.O. No", "PO No:", "PO. No:"))
        draft.supplier_name = _extractLabeled(ws, ("TO:", "TO"))
        eff = _extractLabeled(ws, ("EFFECTIVE DATE :", "EFFECTIVE DATE:", "EFFECTIVE DATE"))
        draft.effective_date = _toDate(eff)
        draft.pr_no = _extractLabeled(ws, ("P.R. No:", "P.R. No", "PR No:"))
        currency, payment = _extractCurrencyAndPayment(ws)
        draft.currency = currency
        draft.payment_term = payment

        found = _findHeaderRow(ws)
        if found is None:
            raise PurchasePoExtractError("HEADER_NOT_FOUND", "未识别到采购明细表头")
        header_row, col_map = found

        line_seq = 0
        empty_streak = 0
        for r in range(header_row + 1, header_row + 1 + MAX_DATA_ROWS):
            if _isStopRow(ws, r):
                break

            item_val = ws.cell(r, col_map["item"]).value
            product = _cellText(ws.cell(r, col_map["product"]).value) if "product" in col_map else ""
            description = (
                _cellText(ws.cell(r, col_map["description"]).value) if "description" in col_map else ""
            )
            qty = _toDecimal(ws.cell(r, col_map["quantity"]).value)
            price = _toDecimal(ws.cell(r, col_map["unit_price"]).value)

            # skip fully empty rows
            if item_val is None and not product and not description and qty is None and price is None:
                empty_streak += 1
                if empty_streak >= 3:
                    break
                continue
            empty_streak = 0

            # require numeric-ish item or at least product/qty
            item_text = _cellText(item_val)
            if item_text and not re.match(r"^\d+$", item_text):
                # non-numeric ITEM usually means we've left the table
                if _normHeader(item_text).startswith(STOP_ROW_PREFIXES):
                    break
                if not product and qty is None:
                    break

            line_seq += 1
            attr = _cellText(ws.cell(r, col_map["attr"]).value) if "attr" in col_map else ""
            supplier_pn = (
                _cellText(ws.cell(r, col_map["supplier_pn"]).value) if "supplier_pn" in col_map else ""
            )
            # some templates put material in column next to color without header match
            if not supplier_pn and "attr" in col_map:
                maybe = _cellText(ws.cell(r, col_map["attr"] + 1).value)
                unit_col = col_map.get("unit")
                if maybe and (unit_col is None or col_map["attr"] + 1 != unit_col):
                    # only take if header row at that col is empty or looks like material
                    hdr = _normHeader(ws.cell(header_row, col_map["attr"] + 1).value)
                    if not hdr or "p/n" in hdr or hdr in ("pc料", "material"):
                        # for 志鑫: COLOR then PC料 without SUPPLIER P/N header
                        if not hdr:
                            pass
                        else:
                            supplier_pn = maybe

            unit = _cellText(ws.cell(r, col_map["unit"]).value) if "unit" in col_map else ""
            amount = _toDecimal(ws.cell(r, col_map["amount"]).value) if "amount" in col_map else None
            if amount is None and qty is not None and price is not None:
                amount = qty * price
            delivery = (
                _toDate(ws.cell(r, col_map["delivery_date"]).value)
                if "delivery_date" in col_map
                else None
            )

            try:
                line_no = int(item_text) if item_text.isdigit() else line_seq
            except ValueError:
                line_no = line_seq

            draft.lines.append(
                PurchasePoLineDraft(
                    line_no=line_no,
                    product=product[:300],
                    description=description[:500],
                    attr_text=attr[:200],
                    supplier_pn=supplier_pn[:120],
                    unit=unit[:40],
                    quantity=qty,
                    unit_price=price,
                    amount=amount,
                    delivery_date=delivery,
                )
            )

        if not draft.lines:
            raise PurchasePoExtractError("NO_LINES", "未解析到明细行")
        return draft
    finally:
        wb.close()
