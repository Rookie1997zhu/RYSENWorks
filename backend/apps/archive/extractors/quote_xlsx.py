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
    # product — no bare "item" (would steal "Item No.")
    "品名": "product_name",
    "产品名称": "product_name",
    "产品名": "product_name",
    "物料名称": "product_name",
    "名称": "product_name",
    "상품명": "product_name",
    "품명": "product_name",
    "product": "product_name",
    "product name": "product_name",
    "item name": "product_name",
    "description": "product_name",
    "description of goods": "product_name",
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
    # unit price — Real Price / SALE / Real / Profit intentionally omitted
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
    "price (cny)": "unit_price",
    "price (krw)": "unit_price",
    "price (usd)": "unit_price",
    "real price total": "amount_total",
    "total (cny)": "amount_total",
    "total (krw)": "amount_total",
    "total (usd)": "amount_total",
    "total price": "amount_total",
    "total amount": "amount_total",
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

# Serial / internal columns that must never map to business fields.
_HEADER_REJECT_RE = re.compile(
    r"^(item\s*no\.?|item\s*#|item\s*number|no\.?|s/?n|sale|real|profit|"
    r"total\s*profit|profit\s*rate|real\s*total|benefit|percentage|"
    r"remarks?|note|备注|비고)$",
    re.I,
)
_HEADER_REJECT_CONTAINS = (
    "item no",
    "real price",
    "profit rate",
    "total profit",
    "real total",
)

_DIGIT_NAME_RE = re.compile(r"^\d+(\.\d+)?$")
_TOTAL_NAME_RE = re.compile(r"^\s*(total|合计|合計|소계|합계)\b", re.I)

CURRENCY_HINTS = {
    "CNY": ("cny", "rmb", "￥", "¥", "元", "人民币", "cny/rmb"),
    "KRW": ("krw", "₩", "원", "韩元", "韓元", "won"),
    # Detected for diagnostics; model may still store as UNKNOWN until USD is added.
    "USD": ("usd", "u.s.d", "us$"),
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
    """Merge multiline headers (e.g. Unit price\\n(CNY) → unit price (cny))."""
    text = str(value or "").replace("\r", "\n")
    text = re.sub(r"\s+", " ", text).strip().lower()
    text = text.replace("（", "(").replace("）", ")")
    return text


def _isRejectedHeader(key: str) -> bool:
    if not key:
        return True
    if _HEADER_REJECT_RE.match(key):
        return True
    return any(token in key for token in _HEADER_REJECT_CONTAINS)


def isValidExtractedProductName(name: str | None) -> bool:
    """Align with pricing.recall.isValidProductName (digit / total rows)."""
    text = (name or "").strip()
    if not text:
        return False
    if _DIGIT_NAME_RE.match(text):
        return False
    if _TOTAL_NAME_RE.match(text):
        return False
    return True


def mapHeader(value) -> str | None:
    key = normalizeHeader(value)
    if not key or _isRejectedHeader(key):
        return None
    if key in HEADER_ALIASES:
        return HEADER_ALIASES[key]
    # Prefer longer aliases first so "product name" wins over "product".
    for alias, field_name in sorted(HEADER_ALIASES.items(), key=lambda x: -len(x[0])):
        if alias in key or key in alias:
            return field_name
    return None


def _rankProductNameHeader(header_text: str) -> int:
    """Higher is better. Prefer Description / 品名 over vague product."""
    h = normalizeHeader(header_text)
    score = 0
    if "description" in h or "品名" in h or "품명" in h or "상품명" in h:
        score += 30
    if "product name" in h or "产品名称" in h or "物料名称" in h:
        score += 25
    if "item name" in h:
        score += 20
    if h in {"product", "名称", "产品名"} or h.startswith("product "):
        score += 10
    if "model" in h or "型号" in h:
        score -= 20
    return score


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
    # Prefer CNY/KRW over USD when multiple hints appear (common on dual-currency PI).
    for code in ("CNY", "KRW", "USD"):
        hints = CURRENCY_HINTS.get(code) or ()
        if any(h in blob for h in hints):
            return code
    return default


def _normalizeStoredCurrency(code: str) -> str:
    """HistoricalQuote.currency only allows CNY/KRW/UNKNOWN today."""
    if code in {"CNY", "KRW"}:
        return code
    return "UNKNOWN"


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


def _rankUnitPriceHeader(header_text: str) -> int:
    """Higher is better. Prefer Unit price (CNY/KRW); Real Price never qualifies."""
    h = normalizeHeader(header_text)
    if "real price" in h or h in {"real", "sale"} or h.startswith("profit"):
        return -100
    score = 0
    cur = detectCurrency(header_text)
    if cur in {"CNY", "KRW"}:
        score += 20
    elif cur == "USD":
        score += 8
    if "unit price" in h or "单价" in h or "단가" in h:
        score += 10
    elif h == "price" or h.startswith("price ("):
        score += 8
    if "total" in h or "合计" in h or "amount" in h:
        score -= 15
    return score


def _headerMapsFromRows(
    rows: list[tuple],
) -> list[tuple[int, dict[str, int], dict[str, str], int]]:
    """rows: list of (row_idx, values_tuple). Returns mapping + header labels."""
    found = []
    for row_idx, values in rows:
        mapping: dict[str, int] = {}
        labels: dict[str, str] = {}
        unit_price_candidates: list[tuple[int, str, int]] = []
        product_name_candidates: list[tuple[int, str, int]] = []
        for col_idx, value in enumerate(values, start=1):
            field_name = mapHeader(value)
            if not field_name:
                continue
            header_text = str(value or "").strip()
            if field_name == "unit_price":
                rank = _rankUnitPriceHeader(header_text)
                if rank > 0:
                    unit_price_candidates.append((col_idx, header_text, rank))
                continue
            if field_name == "amount_total":
                # Not used as line unit price; skip mapping into required fields.
                continue
            if field_name == "product_name":
                product_name_candidates.append(
                    (col_idx, header_text, _rankProductNameHeader(header_text))
                )
                continue
            if field_name not in mapping:
                mapping[field_name] = col_idx
                labels[field_name] = header_text
        if product_name_candidates:
            product_name_candidates.sort(key=lambda item: -item[2])
            col_idx, header_text, _ = product_name_candidates[0]
            mapping["product_name"] = col_idx
            labels["product_name"] = header_text
        if unit_price_candidates:
            unit_price_candidates.sort(key=lambda item: -item[2])
            col_idx, header_text, _ = unit_price_candidates[0]
            mapping["unit_price"] = col_idx
            labels["unit_price"] = header_text
        hit = len(mapping)
        if hit >= 2:
            found.append((row_idx, mapping, labels, hit))
    found.sort(key=lambda item: item[3], reverse=True)
    return found


def _scanSheetCandidate(
    ws, sheet_name: str
) -> tuple[str, int, dict[str, int], dict[str, str], int] | None:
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
    header_row, mapping, labels, hit = maps[0]
    return sheet_name, header_row, mapping, labels, hit


def _bestSheet(path: Path) -> tuple[str, int, dict[str, int], dict[str, str]]:
    """Open workbook once to pick the sheet with the most mapped header columns."""
    try:
        wb = load_workbook(path, read_only=True, data_only=True)
    except InvalidFileException as exc:
        raise ExtractError("INVALID_XLSX", "无法读取 xlsx 文件") from exc
    except Exception as exc:
        raise ExtractError("XLSX_OPEN_FAILED", f"打开 xlsx 失败: {exc}") from exc

    best: tuple[str, int, dict[str, int], dict[str, str], int] = ("", 0, {}, {}, -1)
    try:
        for name in wb.sheetnames:
            candidate = _scanSheetCandidate(wb[name], name)
            if candidate and candidate[4] > best[4]:
                best = candidate
    finally:
        wb.close()

    if best[4] < 0:
        raise ExtractError("QUOTE_HEADER_NOT_FOUND", "未识别到可用报价表头")
    return best[0], best[1], best[2], best[3]


def _extractRowsFromSheet(
    path: Path,
    *,
    sheet_name: str,
    header_row: int,
    mapping: dict[str, int],
    header_labels: dict[str, str],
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

    price_header = header_labels.get("unit_price") or ""
    header_currency = detectCurrency(price_header, *header_labels.values())
    filename_currency = detectCurrency(source_hint, path.name)
    sheet_default = header_currency if header_currency != "UNKNOWN" else filename_currency
    rows: list[QuoteRowDraft] = []
    max_col = min(max(mapping.values()), MAX_SCAN_COLS)
    try:
        ws = wb[sheet_name]
        end_row = header_row + MAX_DATA_ROWS
        for row_idx, row in enumerate(
            ws.iter_rows(min_row=header_row + 1, max_row=end_row, max_col=max_col, values_only=True),
            start=header_row + 1,
        ):
            values = {
                field_name: row[col_idx - 1] if col_idx - 1 < len(row) else None
                for field_name, col_idx in mapping.items()
            }
            product_name = str(values.get("product_name") or "").strip()
            spec_summary = str(values.get("spec_summary") or "").strip()
            # Model/spec fallback when Description empty or stolen serial digits.
            if not isValidExtractedProductName(product_name) and isValidExtractedProductName(
                spec_summary
            ):
                product_name = spec_summary
            qty = parseDecimal(values.get("qty"))
            unit_price_raw = values.get("unit_price")
            unit_price = parseDecimal(unit_price_raw)
            quote_date = parseDate(values.get("quote_date"))
            currency_raw = values.get("currency")
            detected = detectCurrency(
                str(currency_raw or ""),
                str(unit_price_raw or ""),
                price_header,
                product_name,
                spec_summary,
                source_hint,
                path.name,
                default=sheet_default if sheet_default != "UNKNOWN" else "UNKNOWN",
            )
            currency = _normalizeStoredCurrency(detected)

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
                    "header_labels": header_labels,
                    "price_header": price_header,
                    "detected_currency": detected,
                    "cells": {k: (str(v)[:200] if v is not None else None) for k, v in values.items()},
                    "method": EXTRACT_METHOD,
                },
            )
            draft.extract_confidence = scoreConfidence(draft)
            has_name = isValidExtractedProductName(draft.product_name) or bool(
                (draft.spec_summary or "").strip()
            )
            if not (has_name and draft.qty is not None and draft.unit_price is not None):
                continue
            # Drop digit-only / total rows that would fail recall quality gate.
            if not isValidExtractedProductName(draft.product_name):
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

    sheet_name, header_row, mapping, header_labels = _bestSheet(path)
    return _extractRowsFromSheet(
        path,
        sheet_name=sheet_name,
        header_row=header_row,
        mapping=mapping,
        header_labels=header_labels,
        source_hint=source_hint,
    )
