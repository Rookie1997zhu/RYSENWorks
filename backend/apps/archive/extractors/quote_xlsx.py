"""Rule-based primary quote xlsx extractor (rules_v1)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

HEADER_SCAN_ROWS = 25
MAX_DATA_ROWS = 500
MAX_SCAN_COLS = 40
MAX_FILE_BYTES = 25 * 1024 * 1024
EXTRACT_METHOD = "rules_v1"

HEADER_ALIASES: dict[str, str] = {
    # product
    "品名": "product_name",
    "产品名称": "product_name",
    "产品名": "product_name",
    "物料名称": "product_name",
    "名称": "product_name",
    "상품명": "product_name",
    "품명": "product_name",
    "product": "product_name",
    "product name": "product_name",
    "item": "product_name",
    "item name": "product_name",
    "description": "product_name",
    "description (品名)": "product_name",
    # spec
    "规格": "spec_summary",
    "规格型号": "spec_summary",
    "型号": "spec_summary",
    "规格摘要": "spec_summary",
    "사양": "spec_summary",
    "규격": "spec_summary",
    "spec": "spec_summary",
    "specification": "spec_summary",
    "specification(规格)": "spec_summary",
    "model": "spec_summary",
    "model no": "spec_summary",
    "model no(型号)": "spec_summary",
    # qty
    "数量": "qty",
    "订货数量": "qty",
    "报价数量": "qty",
    "qty": "qty",
    "quantity": "qty",
    "수량": "qty",
    "q'ty": "qty",
    "q,ty": "qty",
    "q.ty": "qty",
    "q ty": "qty",
    # unit price
    "单价": "unit_price",
    "报价单价": "unit_price",
    "unit price": "unit_price",
    "u/price": "unit_price",
    "price": "unit_price",
    "amount": "unit_price",
    "단가": "unit_price",
    "unitprice": "unit_price",
    "unit price (usd)": "unit_price",
    "unit price (cny)": "unit_price",
    "unit price (krw)": "unit_price",
    # currency
    "币种": "currency",
    "货币": "currency",
    "currency": "currency",
    "통화": "currency",
    # date
    "报价日期": "quote_date",
    "日期": "quote_date",
    "报价日": "quote_date",
    "date": "quote_date",
    "quote date": "quote_date",
    "견적일": "quote_date",
}

CURRENCY_HINTS = {
    "CNY": ("cny", "rmb", "￥", "¥", "元", "人民币", "cny/rmb"),
    "KRW": ("krw", "₩", "원", "韩元", "韓元", "won"),
}


class ExtractError(Exception):
    def __init__(self, code: str, message: str, details: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


@dataclass
class QuoteRowDraft:
    product_name: str = ""
    spec_summary: str = ""
    qty: Decimal | None = None
    currency: str = "UNKNOWN"
    unit_price: Decimal | None = None
    quote_date: date | None = None
    extract_confidence: str = "low"
    raw_payload: dict = field(default_factory=dict)


def normalizeHeader(value) -> str:
    text = str(value or "").replace("\r", "\n").split("\n", 1)[0]
    text = re.sub(r"\s+", " ", text).strip().lower()
    text = text.replace("（", "(").replace("）", ")")
    return text


def mapHeader(value) -> str | None:
    key = normalizeHeader(value)
    if not key:
        return None
    if key in HEADER_ALIASES:
        return HEADER_ALIASES[key]
    for alias, field_name in HEADER_ALIASES.items():
        if alias in key or key in alias:
            return field_name
    return None


def parseDecimal(value) -> Decimal | None:
    if value is None or value == "":
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, (int, float)):
        try:
            return Decimal(str(value))
        except InvalidOperation:
            return None
    text = str(value).strip()
    if not text:
        return None
    text = text.replace(",", "").replace("，", "")
    text = re.sub(r"[^\d.\-]", "", text)
    if not text or text in {".", "-", "-."}:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def parseDate(value) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y%m%d", "%d/%m/%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
    return None


def detectCurrency(*texts: str, default: str = "UNKNOWN") -> str:
    blob = " ".join(str(t or "") for t in texts).lower()
    if not blob:
        return default
    for code, hints in CURRENCY_HINTS.items():
        if any(h in blob for h in hints):
            return code
    return default


def scoreConfidence(row: QuoteRowDraft) -> str:
    has_name = bool((row.product_name or "").strip() or (row.spec_summary or "").strip())
    has_qty = row.qty is not None
    has_price = row.unit_price is not None
    has_currency = row.currency in {"CNY", "KRW"}
    has_date = row.quote_date is not None
    if has_name and has_qty and has_price and has_currency and has_date:
        return "high"
    if has_name and has_qty and has_price and has_currency:
        return "medium"
    if has_name and has_qty and has_price:
        return "low"
    return "low"


def _headerMapsFromRows(rows: list[tuple]) -> list[tuple[int, dict[str, int], int]]:
    """rows: list of (row_idx, values_tuple)."""
    found = []
    for row_idx, values in rows:
        mapping: dict[str, int] = {}
        for col_idx, value in enumerate(values, start=1):
            field_name = mapHeader(value)
            if field_name and field_name not in mapping:
                mapping[field_name] = col_idx
        hit = len(mapping)
        if hit >= 2:
            found.append((row_idx, mapping, hit))
    found.sort(key=lambda item: item[2], reverse=True)
    return found


def _scanSheetCandidate(ws, sheet_name: str) -> tuple[str, int, dict[str, int], int] | None:
    """Single-pass header scan via iter_rows (safe for read_only sheets)."""
    preview: list[tuple] = []
    for row_idx, row in enumerate(
        ws.iter_rows(min_row=1, max_row=HEADER_SCAN_ROWS, max_col=MAX_SCAN_COLS, values_only=True),
        start=1,
    ):
        preview.append((row_idx, row))
    maps = _headerMapsFromRows(preview)
    if not maps:
        return None
    header_row, mapping, hit = maps[0]
    return sheet_name, header_row, mapping, hit


def _bestSheet(path: Path) -> tuple[str, int, dict[str, int]]:
    """Open workbook once to pick the sheet with the most mapped header columns."""
    try:
        wb = load_workbook(path, read_only=True, data_only=True)
    except InvalidFileException as exc:
        raise ExtractError("INVALID_XLSX", "无法读取 xlsx 文件") from exc
    except Exception as exc:
        raise ExtractError("XLSX_OPEN_FAILED", f"打开 xlsx 失败: {exc}") from exc

    best = ("", 0, {}, -1)
    try:
        for name in wb.sheetnames:
            candidate = _scanSheetCandidate(wb[name], name)
            if candidate and candidate[3] > best[3]:
                best = candidate
    finally:
        wb.close()

    if best[3] < 0:
        raise ExtractError("QUOTE_HEADER_NOT_FOUND", "未识别到可用报价表头")
    return best[0], best[1], best[2]


def _extractRowsFromSheet(
    path: Path,
    *,
    sheet_name: str,
    header_row: int,
    mapping: dict[str, int],
    source_hint: str,
) -> list[QuoteRowDraft]:
    """Re-open workbook and stream only the chosen sheet (read_only iter once)."""
    required_hits = {
        "product_name" in mapping or "spec_summary" in mapping,
        "qty" in mapping,
        "unit_price" in mapping,
    }
    if not all(required_hits):
        raise ExtractError(
            "QUOTE_COLUMNS_INCOMPLETE",
            "表头缺少品名/规格、数量或单价列",
            details={"sheet": sheet_name, "mapping": mapping},
        )

    try:
        wb = load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:
        raise ExtractError("XLSX_OPEN_FAILED", f"打开 xlsx 失败: {exc}") from exc

    filename_currency = detectCurrency(source_hint, path.name)
    rows: list[QuoteRowDraft] = []
    max_col = min(max(mapping.values()), MAX_SCAN_COLS)
    try:
        ws = wb[sheet_name]
        end_row = header_row + MAX_DATA_ROWS
        for row_idx, row in enumerate(
            ws.iter_rows(min_row=header_row + 1, max_row=end_row, max_col=max_col, values_only=True),
            start=header_row + 1,
        ):
            values = {field_name: row[col_idx - 1] if col_idx - 1 < len(row) else None for field_name, col_idx in mapping.items()}
            product_name = str(values.get("product_name") or "").strip()
            spec_summary = str(values.get("spec_summary") or "").strip()
            qty = parseDecimal(values.get("qty"))
            unit_price = parseDecimal(values.get("unit_price"))
            quote_date = parseDate(values.get("quote_date"))
            currency_raw = values.get("currency")
            currency = detectCurrency(
                str(currency_raw or ""),
                product_name,
                spec_summary,
                source_hint,
                default=filename_currency if filename_currency != "UNKNOWN" else "UNKNOWN",
            )
            if currency_raw and isinstance(currency_raw, str):
                currency = detectCurrency(currency_raw, default=currency)

            if not product_name and not spec_summary and qty is None and unit_price is None:
                continue

            draft = QuoteRowDraft(
                product_name=product_name[:300],
                spec_summary=spec_summary[:500],
                qty=qty,
                currency=currency,
                unit_price=unit_price,
                quote_date=quote_date,
                raw_payload={
                    "sheet": sheet_name,
                    "header_row": header_row,
                    "row": row_idx,
                    "mapping": mapping,
                    "cells": {k: (str(v)[:200] if v is not None else None) for k, v in values.items()},
                    "method": EXTRACT_METHOD,
                },
            )
            draft.extract_confidence = scoreConfidence(draft)
            has_name = bool(draft.product_name or draft.spec_summary)
            if not (has_name and draft.qty is not None and draft.unit_price is not None):
                continue
            rows.append(draft)
    finally:
        wb.close()

    if not rows:
        raise ExtractError(
            "QUOTE_ROWS_EMPTY",
            "未解析到有效报价行",
            details={"sheet": sheet_name, "mapping": mapping},
        )
    return rows


def extractQuoteRowsFromXlsx(path: str | Path, *, source_hint: str = "") -> list[QuoteRowDraft]:
    path = Path(path)
    if path.suffix.lower() != ".xlsx":
        raise ExtractError("UNSUPPORTED_FORMAT", "仅支持 .xlsx 主报价文件")

    try:
        size = path.stat().st_size
    except OSError as exc:
        raise ExtractError("XLSX_OPEN_FAILED", f"无法访问文件: {exc}") from exc
    if size > MAX_FILE_BYTES:
        raise ExtractError(
            "XLSX_TOO_LARGE",
            f"xlsx 超过大小上限 ({MAX_FILE_BYTES} bytes)",
            details={"size": size},
        )

    sheet_name, header_row, mapping = _bestSheet(path)
    return _extractRowsFromSheet(
        path,
        sheet_name=sheet_name,
        header_row=header_row,
        mapping=mapping,
        source_hint=source_hint,
    )
