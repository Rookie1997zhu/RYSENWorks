"""Rule-based primary quote xlsx extractor (rules_v1)."""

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

HEADER_SCAN_ROWS = 25
MAX_DATA_ROWS = 500
MAX_SCAN_COLS = 40
MAX_FILE_BYTES = 25 * 1024 * 1024
EXTRACT_METHOD = "rules_v1"
IMAGE_MIN_BYTES = 2 * 1024
IMAGE_MAX_BYTES = 5 * 1024 * 1024
ALLOWED_IMAGE_EXTS = {"png", "jpeg", "jpg"}
CONTENT_TYPE_BY_EXT = {
    "png": "image/png",
    "jpeg": "image/jpeg",
    "jpg": "image/jpeg",
}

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
    # remarks → merged into spec_summary at extract time
    "remarks": "remarks",
    "remark": "remarks",
    "note": "remarks",
    "notes": "remarks",
    "备注": "remarks",
    "비고": "remarks",
    "remarks/hs code": "remarks",
}

# Serial / internal columns that must never map to business fields.
# Remarks/notes are allowed (mapped to remarks → spec_summary).
_HEADER_REJECT_RE = re.compile(
    r"^(item\s*no\.?|item\s*#|item\s*number|no\.?|s/?n|sale|real|profit|"
    r"total\s*profit|profit\s*rate|real\s*total|benefit|percentage)$",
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

# Bare price headers need letterhead / path inference (Misterlee Total sheets).
_BARE_UNIT_PRICE_RE = re.compile(r"^(unit\s*price|单价|단가)$", re.I)
_CNY_LETTERHEAD_RE = re.compile(
    r"(dongguan|东莞|瑞蕴|rysen\s+electronic|hellomisterlee\.com)",
    re.I,
)


class ExtractError(Exception):
    def __init__(self, code: str, message: str, details: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


# Whole-cell / primary fee phrases (no bare 금형 / nRe / SAMPLE).
_FEE_EXACT = {
    "샘플비용",
    "샘플비",
    "샘플구매",
    "금형비용",
    "게토바시",
    "게토바시금형",
    "게토바시 금형",
    "제품비용",
    "개발비",
    "개발비용",
    "금형수정비용",
    "sample fee",
    "sample cost",
    "mold fee",
    "mold cost",
    "tooling",
    "tooling fee",
    "模具费",
    "样品费",
}
_FEE_LABEL_MAX_LEN = 100
_FEE_TOTAL_RE = re.compile(r"(합계|合计|total)", re.I)
_FEE_EXCLUDE_EXACT = {
    "게토바시생산",
}
_FEE_CORE = (
    r"(?:금형비용|샘플비용|샘플비|샘플구매|제품비용|개발비용|개발비|금형수정비용|"
    r"sample\s*fee|sample\s*cost|mold\s*fee|mold\s*cost|tooling(?:\s*fee)?|模具费|样品费)"
)
_FEE_TRAIL = r"(?:\s+[^\s/+]{1,40}){0,4}"
_FEE_REGEXES = (
    re.compile(r"^\d+\s*차\s*샘플\s*수정$", re.I),
    re.compile(r"^\d+\s*차\s*금형수정비용$", re.I),
    re.compile(r"^\d+\s*차\s*금형\s*수정(\s*비용)?$", re.I),
    # Prefix: optional qualifier + fee core + short tokens / +fee / parenthetical.
    re.compile(
        rf"^(?:양산|추가|압출)?\s*{_FEE_CORE}"
        rf"(?:\s*[A-Za-z0-9]+)?{_FEE_TRAIL}"
        rf"(?:\s*\+\s*{_FEE_CORE})?(?:\s*[\(（].*)?$",
        re.I,
    ),
    # Suffix: short product hint then fee core, optional letter/digit or parenthetical.
    re.compile(
        rf"^.{{1,80}}{_FEE_CORE}(?:\s*[A-Za-z0-9]+)?(?:\s*[\(（].*)?$",
        re.I,
    ),
    # Glued prefix like PVC샘플비용 1
    re.compile(rf"^[A-Za-z0-9]{{1,20}}{_FEE_CORE}(?:\s*[A-Za-z0-9]+)?$", re.I),
    # 게토바시 family (not 게토바시생산).
    re.compile(r"^게토바시(?:\s*금형)?(?:\s*[A-Za-z])?(?:\s*비용)?$", re.I),
    # Composite: 샘플 및 금형수정비용 / 샘플비용 +금형비용
    re.compile(r"^샘플\s*및\s*금형수정비용$", re.I),
    re.compile(r"^샘플비용\s*\+\s*금형비용$", re.I),
)


LINE_TYPE_PRODUCT = "product"
LINE_TYPE_PRODUCTION = "production"
LINE_TYPE_MOLD = "mold"
LINE_TYPE_SAMPLE = "sample"
LINE_TYPE_JIG = "jig"
LINE_TYPE_REWORK = "rework"
LINE_TYPE_OTHER_FEE = "other_fee"

_ROLE_LINE_TYPES = {
    LINE_TYPE_PRODUCTION,
    LINE_TYPE_MOLD,
    LINE_TYPE_SAMPLE,
    LINE_TYPE_JIG,
    LINE_TYPE_REWORK,
    LINE_TYPE_OTHER_FEE,
}

_FOLDER_TRAIL_TOKENS = {
    "MOLD",
    "SAMPLE",
    "SAMPLES",
    "ADD",
    "MASS",
    "FEE",
    "FEES",
    "PI",
    "QUOTATION",
    "QUOTE",
    "DOCUMENTS",
    "비용",
    "금형",
    "샘플",
    "양산",
    "金型",
    "模具",
    "样品",
    "量产",
}

_SECTION_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"^(양산비용|양산비|量产|量產|mass\s*prod)", re.I), LINE_TYPE_PRODUCTION),
    (re.compile(r"^(금형비용|금형비|模具|开模|mold\s*(fee|cost)?)$", re.I), LINE_TYPE_MOLD),
    (re.compile(r"^(샘플비용|샘플비|样品|sample\s*(fee|cost)?)$", re.I), LINE_TYPE_SAMPLE),
)

_GENERIC_ROLE_EXACT = {
    "금형": LINE_TYPE_MOLD,
    "양산": LINE_TYPE_PRODUCTION,
    "샘플": LINE_TYPE_SAMPLE,
    "jig": LINE_TYPE_JIG,
    "mold": LINE_TYPE_MOLD,
    "sample": LINE_TYPE_SAMPLE,
    "tooling": LINE_TYPE_MOLD,
}


@dataclass
class QuoteRowDraft:
    product_name: str = ""
    spec_summary: str = ""
    qty: Decimal | None = None
    currency: str = "UNKNOWN"
    unit_price: Decimal | None = None
    quote_date: date | None = None
    extract_confidence: str = "low"
    line_type: str = ""
    fee_label: str = ""
    raw_payload: dict = field(default_factory=dict)
    # In-memory only; never serialized into raw_payload JSON.
    image_bytes: bytes | None = None
    image_content_type: str = ""
    image_ext: str = ""


def normalizeFeeLabel(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "").strip())


def isFeeLineLabel(text: str | None) -> bool:
    """True when the cell is primarily a fee/sample/mold charge label."""
    label = normalizeFeeLabel(text or "")
    if not label or len(label) > _FEE_LABEL_MAX_LEN:
        return False
    compact = label.replace(" ", "").lower()
    if compact in {x.replace(" ", "").lower() for x in _FEE_EXCLUDE_EXACT}:
        return False
    if _FEE_TOTAL_RE.search(label):
        return False
    exact_compact = {normalizeFeeLabel(x).replace(" ", "").lower() for x in _FEE_EXACT}
    if compact in exact_compact:
        return True
    if label.lower() in _FEE_EXACT:
        return True
    return any(rx.match(label) for rx in _FEE_REGEXES)


def cleanQuoteContextName(name: str) -> str:
    text = str(name or "").replace("\\", "/").strip()
    if not text:
        return ""
    text = text.split("/")[-1]
    if text.lower().endswith(".xlsx"):
        text = text[: -len(".xlsx")]
    text = re.sub(r"\s+", " ", text).strip()
    return text[:300]


def deriveOrderProductName(order_folder: str, order_code: str = "") -> str:
    """Derive catalog product name from order folder (strip code + trail modifiers)."""
    text = cleanQuoteContextName(order_folder)
    if not text:
        return ""
    code = (order_code or "").strip()
    if code:
        pattern = re.compile(rf"^{re.escape(code)}\s+", re.I)
        text = pattern.sub("", text).strip(" -_")
    else:
        matched = re.match(r"^(RY[-A-Z0-9]+)\s+", text, re.I)
        if matched:
            text = text[matched.end() :].strip(" -_")
    tokens = [t for t in text.split() if t]
    while tokens:
        trail = re.sub(r"[()（）\[\]【】]", "", tokens[-1]).upper()
        if trail in _FOLDER_TRAIL_TOKENS or trail.endswith("비용"):
            tokens.pop()
            continue
        break
    while tokens:
        head = re.sub(r"[()（）\[\]【】]", "", tokens[0]).upper()
        if head in {"ADD", "MASS"}:
            tokens.pop(0)
            continue
        break
    return " ".join(tokens)[:300]


def sectionTypeFromLabel(text: str | None) -> str:
    label = normalizeFeeLabel(text or "")
    if not label or len(label) > 40:
        return ""
    for pattern, line_type in _SECTION_RULES:
        if pattern.search(label):
            return line_type
    return ""


def detectSectionTypeFromValues(values) -> str:
    for value in values or ():
        if value is None or value == "":
            continue
        hit = sectionTypeFromLabel(str(value))
        if hit:
            return hit
    return ""


def _lineTypeFromFeePhrase(label: str) -> str:
    compact = label.replace(" ", "").lower()
    if compact in _GENERIC_ROLE_EXACT:
        return _GENERIC_ROLE_EXACT[compact]
    if re.search(r"(^|[^A-Za-z])jig([^A-Za-z]|$)", label, re.I) or "治具" in label:
        return LINE_TYPE_JIG
    if re.search(r"(수정|改模|修模|\d+\s*차\s*샘플)", label, re.I):
        return LINE_TYPE_REWORK
    short_or_fee = len(label) <= 40 or isFeeLineLabel(label)
    if short_or_fee and (
        "금형" in compact
        or "초음파" in compact
        or "模具" in label
        or "开模" in label
        or re.search(r"(^|[^A-Za-z])(mold|tooling)([^A-Za-z]|$)", label, re.I)
    ):
        return LINE_TYPE_MOLD
    if short_or_fee and (
        "양산" in compact
        or "量产" in label
        or "量產" in label
        or re.search(r"(^|[^A-Za-z])mass([^A-Za-z]|$)", label, re.I)
    ):
        return LINE_TYPE_PRODUCTION
    if short_or_fee and (
        "샘플" in compact
        or "样品" in label
        or re.search(r"(^|[^A-Za-z])sample([^A-Za-z]|$)", label, re.I)
    ):
        return LINE_TYPE_SAMPLE
    if isFeeLineLabel(label):
        return LINE_TYPE_OTHER_FEE
    return ""


def isGenericRoleLabel(text: str | None) -> bool:
    label = normalizeFeeLabel(text or "")
    if not label:
        return False
    if label.replace(" ", "").lower() in _GENERIC_ROLE_EXACT:
        return True
    if isFeeLineLabel(label):
        return True
    line_type = _lineTypeFromFeePhrase(label)
    return line_type in _ROLE_LINE_TYPES and len(label) <= 40


def classifyLineType(
    cell: str | None,
    section: str = "",
    qty: Decimal | None = None,
    unit_price: Decimal | None = None,
) -> str:
    """Priority: jig/rework > section > mass-qty heuristic on role labels > keywords > product."""
    label = normalizeFeeLabel(cell or "")
    compact = label.replace(" ", "").lower()
    strong = _lineTypeFromFeePhrase(label) if label else ""
    if strong in {LINE_TYPE_JIG, LINE_TYPE_REWORK}:
        return strong
    if section in {
        LINE_TYPE_PRODUCTION,
        LINE_TYPE_MOLD,
        LINE_TYPE_SAMPLE,
    }:
        return section
    # Without section, large qty + cheap unit price on role/fee labels => production unit price.
    if (
        qty is not None
        and qty >= 100
        and unit_price is not None
        and unit_price < 500
        and (
            compact in _GENERIC_ROLE_EXACT
            or strong
            in {
                LINE_TYPE_MOLD,
                LINE_TYPE_PRODUCTION,
                LINE_TYPE_SAMPLE,
                LINE_TYPE_OTHER_FEE,
            }
            or not label
        )
    ):
        return LINE_TYPE_PRODUCTION
    if strong:
        return strong
    if compact in _GENERIC_ROLE_EXACT:
        return _GENERIC_ROLE_EXACT[compact]
    if isFeeLineLabel(label):
        return LINE_TYPE_OTHER_FEE
    if isGenericRoleLabel(label):
        return _lineTypeFromFeePhrase(label) or LINE_TYPE_OTHER_FEE
    return LINE_TYPE_PRODUCT


def applyQuoteSemantics(
    drafts: list[QuoteRowDraft],
    *,
    order_product_name: str = "",
    context_name: str = "",
) -> list[QuoteRowDraft]:
    """Set line_type/fee_label; role rows use order catalog product as product_name."""
    catalog = (order_product_name or "").strip() or cleanQuoteContextName(context_name)
    for draft in drafts:
        payload = dict(draft.raw_payload or {})
        cells = payload.get("cells") or {}
        original = normalizeFeeLabel(
            cells.get("product_name")
            or draft.fee_label
            or draft.product_name
            or ""
        )
        # Strip legacy "folder / fee" form when re-classifying.
        if " / " in original and catalog and original.startswith(catalog):
            original = normalizeFeeLabel(original.split(" / ", 1)[-1])
        elif " / " in original:
            maybe_fee = normalizeFeeLabel(original.split(" / ", 1)[-1])
            if isFeeLineLabel(maybe_fee) or isGenericRoleLabel(maybe_fee):
                original = maybe_fee
        section = str(payload.get("section_type") or "")
        line_type = classifyLineType(original, section, draft.qty, draft.unit_price)
        draft.line_type = line_type
        payload["line_type"] = line_type
        if section:
            payload["section_type"] = section

        role_row = line_type in _ROLE_LINE_TYPES or isGenericRoleLabel(original)
        if role_row and original:
            draft.fee_label = original[:200]
            if catalog:
                draft.product_name = catalog[:300]
            else:
                draft.product_name = original[:300]
            if not (draft.spec_summary or "").strip():
                draft.spec_summary = draft.fee_label[:500]
            payload["fee_line"] = True
            if catalog:
                payload["context_source"] = payload.get("context_source") or "order_folder"
        else:
            draft.fee_label = ""
            draft.line_type = LINE_TYPE_PRODUCT
            payload["line_type"] = LINE_TYPE_PRODUCT
            payload.pop("fee_line", None)

        draft.raw_payload = payload
        draft.extract_confidence = scoreConfidence(draft)
    return drafts


def enrichFeeLineDrafts(drafts: list[QuoteRowDraft], context_name: str = "") -> list[QuoteRowDraft]:
    """Backward-compatible wrapper: apply order-context semantics to fee/role rows."""
    return applyQuoteSemantics(drafts, order_product_name="", context_name=context_name)


def _imageExtAndType(fmt: str | None, path_hint: str = "") -> tuple[str, str] | None:
    raw = (fmt or Path(path_hint or "").suffix.lstrip(".") or "").lower().strip(".")
    if raw == "jpg":
        raw = "jpeg"
    if raw not in {"png", "jpeg"}:
        return None
    ext = "jpg" if raw == "jpeg" else "png"
    return ext, CONTENT_TYPE_BY_EXT[raw]


def _detectPictureColumn(header_labels: dict[str, str], mapping: dict[str, int]) -> int | None:
    for field_name, label in (header_labels or {}).items():
        key = normalizeHeader(label)
        if any(token in key for token in ("picture", "사진", "图片", "image")):
            return mapping.get(field_name)
    # Common PI layout: Picture sits to the right of Description/Model.
    product_col = mapping.get("product_name") or mapping.get("spec_summary")
    if product_col:
        return product_col + 1
    return None


def _readImageBytes(img) -> tuple[bytes | None, str]:
    try:
        data = img._data()
    except Exception as exc:
        return None, f"read_failed:{exc}"
    if not data:
        return None, "empty"
    return data, ""


def extractSheetImages(
    path: Path,
    *,
    sheet_name: str,
    picture_col: int | None = None,
) -> dict[int, dict]:
    """
    Non-read_only pass: map Excel 1-based row -> best png/jpeg blob.
    openpyxl anchor rows are 0-based.
    """
    by_row: dict[int, list[dict]] = {}
    try:
        wb = load_workbook(path, read_only=False, data_only=False)
    except Exception as exc:
        logger.warning("quote image workbook open failed path=%s err=%s", path, exc)
        return {}
    try:
        if sheet_name not in wb.sheetnames:
            return {}
        ws = wb[sheet_name]
        images = list(getattr(ws, "_images", None) or [])
        for img in images:
            anchor = getattr(img, "anchor", None)
            from_anchor = getattr(anchor, "_from", None) if anchor is not None else None
            if from_anchor is None:
                continue
            try:
                excel_row = int(from_anchor.row) + 1
                excel_col = int(from_anchor.col) + 1
            except Exception:
                continue
            fmt = getattr(img, "format", None)
            path_hint = getattr(img, "path", "") or ""
            typed = _imageExtAndType(fmt, path_hint)
            if not typed:
                continue
            ext, content_type = typed
            data, err = _readImageBytes(img)
            if not data:
                continue
            if len(data) < IMAGE_MIN_BYTES:
                continue
            if len(data) > IMAGE_MAX_BYTES:
                continue
            by_row.setdefault(excel_row, []).append(
                {
                    "bytes": data,
                    "content_type": content_type,
                    "ext": ext,
                    "col": excel_col,
                    "anchor_row": excel_row,
                }
            )
    except Exception as exc:
        logger.warning("quote image scan failed path=%s sheet=%s err=%s", path, sheet_name, exc)
        return {}
    finally:
        try:
            wb.close()
        except Exception:
            pass

    chosen: dict[int, dict] = {}
    for row_idx, items in by_row.items():
        if picture_col is not None:
            preferred = [x for x in items if x.get("col") == picture_col]
            if preferred:
                chosen[row_idx] = preferred[0]
                continue
        chosen[row_idx] = items[0]
    return chosen


def attachImagesToDrafts(
    drafts: list[QuoteRowDraft],
    images_by_row: dict[int, dict],
) -> list[QuoteRowDraft]:
    for draft in drafts:
        row_idx = (draft.raw_payload or {}).get("row")
        if not isinstance(row_idx, int):
            continue
        blob = images_by_row.get(row_idx)
        if not blob:
            continue
        draft.image_bytes = blob["bytes"]
        draft.image_content_type = blob["content_type"]
        draft.image_ext = blob["ext"]
        payload = dict(draft.raw_payload or {})
        payload["image_anchor_row"] = blob.get("anchor_row")
        payload["image_anchor_col"] = blob.get("col")
        draft.raw_payload = payload
    return drafts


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


def _isBareUnitPriceHeader(text: str | None) -> bool:
    return bool(_BARE_UNIT_PRICE_RE.match(normalizeHeader(text or "")))


def _inferSheetCurrencyDefault(
    price_header: str,
    header_labels: dict[str, str],
    preview_texts: list[str],
    source_hint: str = "",
    path_name: str = "",
) -> str:
    """Sheet-level currency default; may return USD for diagnostics before normalize."""
    label_values = list((header_labels or {}).values())
    direct = detectCurrency(price_header, *label_values)
    if direct != "UNKNOWN":
        return direct
    path_hit = detectCurrency(source_hint, path_name)
    if path_hit != "UNKNOWN":
        return path_hit
    if not _isBareUnitPriceHeader(price_header):
        return "UNKNOWN"
    context_texts = [*(preview_texts or []), source_hint, path_name]
    inferred = detectCurrency(*context_texts)
    if inferred != "UNKNOWN":
        return inferred
    blob = " ".join(str(t or "") for t in context_texts)
    if _CNY_LETTERHEAD_RE.search(blob):
        return "CNY"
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
    """Higher is better. Priority: CNY > KRW > USD > bare; Real Price never qualifies."""
    h = normalizeHeader(header_text)
    if "real price" in h or h in {"real", "sale"} or h.startswith("profit"):
        return -100
    score = 0
    cur = detectCurrency(header_text)
    if cur == "CNY":
        score += 30
    elif cur == "KRW":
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
            # CNY > KRW > USD via rank; col_idx breaks remaining ties.
            unit_price_candidates.sort(key=lambda item: (-item[2], item[0]))
            col_idx, header_text, _ = unit_price_candidates[0]
            mapping["unit_price"] = col_idx
            labels["unit_price"] = header_text
            if len(unit_price_candidates) >= 2:
                alt_col, alt_header, _ = unit_price_candidates[1]
                mapping["alt_unit_price"] = alt_col
                labels["alt_price_header"] = alt_header
        hit = len(mapping)
        # Count only business fields for hit threshold (ignore alt_* sidecar).
        business_hit = sum(
            1 for key in mapping if key in {"product_name", "spec_summary", "qty", "unit_price", "currency", "quote_date", "remarks"}
        )
        if business_hit >= 2:
            found.append((row_idx, mapping, labels, business_hit))
    found.sort(key=lambda item: item[3], reverse=True)
    return found


_SHEET_NAME_PI_RE = re.compile(
    r"(purchase\s*order|proforma|quotation|\bpi\b)",
    re.I,
)
_SHEET_NAME_BOM_RE = re.compile(
    r"(pcb|bom|part\s*list|零件|物料)",
    re.I,
)
_BARE_PRICE_HEADER_RE = re.compile(r"^(单价|단가|price)$", re.I)
_SPEC_LABEL_RE = re.compile(r"(specification|规格型号|规格|사양|규격)", re.I)


def _scoreSheetCandidate(
    sheet_name: str,
    mapping: dict[str, int],
    labels: dict[str, str],
    hit: int,
) -> int:
    """Business-weighted sheet score: prefer PI with CNY/KRW over BOM parts sheets."""
    score = int(hit or 0)
    name = str(sheet_name or "")
    if _SHEET_NAME_PI_RE.search(name):
        score += 30
    if _SHEET_NAME_BOM_RE.search(name):
        score -= 50

    price_header = str(labels.get("unit_price") or "").strip()
    price_currency = detectCurrency(price_header) if price_header else "UNKNOWN"
    if price_currency in {"CNY", "KRW"}:
        score += 40

    product_label = normalizeHeader(labels.get("product_name") or "")
    qty_label = normalizeHeader(labels.get("qty") or "")
    has_description = "description" in product_label or "품명" in product_label or "品名" in product_label
    has_qty = bool(qty_label) and (
        "qty" in qty_label or "q'ty" in qty_label or "수량" in qty_label or "数量" in qty_label
    )
    has_picture = any(
        token in normalizeHeader(label)
        for label in (labels or {}).values()
        for token in ("picture", "사진", "图片", "image")
    )
    # Picture often only appears on the Model sub-header row; also treat mapped
    # product+qty with currency-tagged unit price as PI-like layout.
    if has_description and has_qty and (has_picture or price_currency in {"CNY", "KRW"}):
        score += 10

    bare_price = bool(_BARE_PRICE_HEADER_RE.match(normalizeHeader(price_header)))
    has_spec_col = "spec_summary" in mapping or any(
        _SPEC_LABEL_RE.search(str(label or "")) for label in (labels or {}).values()
    )
    if bare_price and price_currency == "UNKNOWN" and has_spec_col:
        score -= 25

    return score


def _scanSheetCandidate(
    ws, sheet_name: str
) -> tuple[str, int, dict[str, int], dict[str, str], int, int] | None:
    """Single-pass header scan via iter_rows (safe for read_only sheets).

    Returns (sheet_name, header_row, mapping, labels, hit, score).
    """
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
    score = _scoreSheetCandidate(sheet_name, mapping, labels, hit)
    return sheet_name, header_row, mapping, labels, hit, score


def _bestSheet(path: Path) -> tuple[str, int, dict[str, int], dict[str, str]]:
    """Open workbook once; pick sheet by business score, falling back to column hits."""
    try:
        wb = load_workbook(path, read_only=True, data_only=True)
    except InvalidFileException as exc:
        raise ExtractError("INVALID_XLSX", "无法读取 xlsx 文件") from exc
    except Exception as exc:
        raise ExtractError("XLSX_OPEN_FAILED", f"打开 xlsx 失败: {exc}") from exc

    candidates: list[tuple[str, int, dict[str, int], dict[str, str], int, int]] = []
    try:
        for name in wb.sheetnames:
            candidate = _scanSheetCandidate(wb[name], name)
            if candidate:
                candidates.append(candidate)
    finally:
        wb.close()

    if not candidates:
        raise ExtractError("QUOTE_HEADER_NOT_FOUND", "未识别到可用报价表头")

    # Prefer business score; if no sheet got a meaningful bonus (all low/negative),
    # fall back to mapped-column hit count so sole BOM workbooks still extract.
    best_score = max(item[5] for item in candidates)
    if best_score >= 2:
        best = max(candidates, key=lambda item: (item[5], item[4]))
    else:
        best = max(candidates, key=lambda item: (item[4], item[5]))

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
    alt_price_header = str(header_labels.get("alt_price_header") or "").strip()
    alt_detected_currency = (
        detectCurrency(alt_price_header) if alt_price_header else ""
    )
    rows: list[QuoteRowDraft] = []
    max_col = max(max(mapping.values()), MAX_SCAN_COLS)
    max_col = min(max_col, MAX_SCAN_COLS)
    current_section = ""
    try:
        ws = wb[sheet_name]
        preview_texts: list[str] = []
        preview_end = max(header_row, min(HEADER_SCAN_ROWS, header_row + 2))
        for prow in ws.iter_rows(
            min_row=1, max_row=preview_end, max_col=max_col, values_only=True
        ):
            for cell in prow:
                if cell is None or cell == "":
                    continue
                preview_texts.append(str(cell)[:200])
        # Infer default from business labels only (ignore alt_* sidecar keys).
        infer_labels = {
            k: v
            for k, v in (header_labels or {}).items()
            if not str(k).startswith("alt_")
        }
        sheet_default = _inferSheetCurrencyDefault(
            price_header,
            infer_labels,
            preview_texts,
            source_hint=source_hint,
            path_name=path.name,
        )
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
            model_spec = str(values.get("spec_summary") or "").strip()
            remarks = str(values.get("remarks") or "").strip()
            # Remarks preferred for stored spec_summary when present.
            spec_summary = remarks if remarks else model_spec
            # Model/spec fallback when Description empty or stolen serial digits.
            if not isValidExtractedProductName(product_name) and isValidExtractedProductName(
                model_spec
            ):
                product_name = model_spec
            qty = parseDecimal(values.get("qty"))
            unit_price_raw = values.get("unit_price")
            unit_price = parseDecimal(unit_price_raw)
            quote_date = parseDate(values.get("quote_date"))
            alt_unit_price_raw = values.get("alt_unit_price")
            alt_unit_price = parseDecimal(alt_unit_price_raw)

            section_hit = detectSectionTypeFromValues(row)
            if section_hit and qty is None and unit_price is None:
                current_section = section_hit
                continue
            if section_hit and not product_name and not spec_summary:
                current_section = section_hit
                continue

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

            raw_payload: dict = {
                "sheet": sheet_name,
                "header_row": header_row,
                "row": row_idx,
                "mapping": mapping,
                "header_labels": header_labels,
                "price_header": price_header,
                "detected_currency": detected,
                "sheet_currency_default": sheet_default,
                "section_type": current_section,
                "cells": {
                    k: (str(v)[:200] if v is not None else None) for k, v in values.items()
                },
                "method": EXTRACT_METHOD,
            }
            if alt_price_header:
                raw_payload["alt_price_header"] = alt_price_header
                raw_payload["alt_detected_currency"] = alt_detected_currency or detectCurrency(
                    alt_price_header, str(alt_unit_price_raw or "")
                )
                if alt_unit_price is not None:
                    raw_payload["alt_unit_price"] = str(alt_unit_price)

            draft = QuoteRowDraft(
                product_name=product_name[:300],
                spec_summary=spec_summary[:500],
                qty=qty,
                currency=currency,
                unit_price=unit_price,
                quote_date=quote_date,
                raw_payload=raw_payload,
            )
            draft.extract_confidence = scoreConfidence(draft)
            has_name = isValidExtractedProductName(draft.product_name) or bool(
                (draft.spec_summary or "").strip()
            )
            if not (has_name and draft.qty is not None and draft.unit_price is not None):
                continue
            # Zero / negative unit price never enters recall quality gate — skip.
            if draft.unit_price <= 0:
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
    drafts = _extractRowsFromSheet(
        path,
        sheet_name=sheet_name,
        header_row=header_row,
        mapping=mapping,
        header_labels=header_labels,
        source_hint=source_hint,
    )
    try:
        picture_col = _detectPictureColumn(header_labels, mapping)
        images_by_row = extractSheetImages(
            path,
            sheet_name=sheet_name,
            picture_col=picture_col,
        )
        if images_by_row:
            attachImagesToDrafts(drafts, images_by_row)
    except Exception as exc:
        logger.warning("quote image attach skipped path=%s err=%s", path, exc)
    return drafts
