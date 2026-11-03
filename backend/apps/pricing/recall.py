"""Historical quote keyword recall + desensitization for Stage D / A+B."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from django.db.models import Q, QuerySet

from apps.archive.models import HistoricalQuote

CANDIDATE_LIMIT = 20
QTY_REL_TOLERANCE = Decimal("0.35")

# Synonym groups: any member expands to all members for token matching.
ALIAS_GROUPS: tuple[tuple[str, ...], ...] = (
    ("pcb", "pcba", "主板", "控制板", "제어보드", "회로기판"),
    ("pvc", "软胶", "실리콘", "실리콘몰드"),
    ("양산", "量产", "量產", "mass"),
    ("샘플", "样品", "樣品", "sample"),
    ("proforma", "pi", "quotation", "견적", "报价", "報價"),
)

_TOTAL_NAME_RE = re.compile(r"^\s*(total|合计|合計|소계|합계)\b", re.I)
_DIGIT_NAME_RE = re.compile(r"^\d+(\.\d+)?$")


def _aliasExpand(token: str) -> list[str]:
    key = token.lower()
    expanded = [token]
    for group in ALIAS_GROUPS:
        lowers = [g.lower() for g in group]
        if key in lowers:
            for g in group:
                if g not in expanded:
                    expanded.append(g)
            break
    return expanded


def _tokens(*texts: str) -> list[str]:
    blob = " ".join(str(t or "") for t in texts)
    parts = re.findall(r"[A-Za-z0-9\u4e00-\u9fff\uac00-\ud7a3]{2,}", blob)
    seen = set()
    out = []
    for part in parts:
        for token in _aliasExpand(part):
            key = token.lower()
            if key in seen:
                continue
            seen.add(key)
            out.append(token)
            if len(out) >= 16:
                return out
    return out


def isValidProductName(name: str | None) -> bool:
    text = (name or "").strip()
    if not text:
        return False
    if _DIGIT_NAME_RE.match(text):
        return False
    if _TOTAL_NAME_RE.match(text):
        return False
    return True


def passesQualityGate(quote: HistoricalQuote) -> bool:
    if quote.unit_price is None or Decimal(quote.unit_price) <= 0:
        return False
    if quote.currency not in {
        HistoricalQuote.Currency.CNY,
        HistoricalQuote.Currency.KRW,
    }:
        return False
    if not isValidProductName(quote.product_name):
        return False
    return True


def isJunkQuote(quote: HistoricalQuote) -> bool:
    """Inverse of quality gate for admin filtering / reject command."""
    return not passesQualityGate(quote)


def qualityFilterQ() -> Q:
    junk_name = (
        Q(product_name="")
        | Q(product_name__regex=r"^\d+(\.\d+)?$")
        | Q(product_name__istartswith="total")
        | Q(product_name__istartswith="合计")
        | Q(product_name__istartswith="合計")
        | Q(product_name__istartswith="소계")
        | Q(product_name__istartswith="합계")
    )
    return (
        Q(unit_price__isnull=False)
        & Q(unit_price__gt=0)
        & Q(currency__in=[HistoricalQuote.Currency.CNY, HistoricalQuote.Currency.KRW])
        & ~junk_name
    )


def eligibleHistoricalQuotesQs() -> QuerySet:
    """approved|pending + medium|high + quality gate (Proforma-like priced rows)."""
    return (
        HistoricalQuote.objects.filter(
            review_status__in=[
                HistoricalQuote.ReviewStatus.APPROVED,
                HistoricalQuote.ReviewStatus.PENDING,
            ],
            extract_confidence__in=[
                HistoricalQuote.ExtractConfidence.MEDIUM,
                HistoricalQuote.ExtractConfidence.HIGH,
            ],
        )
        .filter(qualityFilterQ())
    )


@dataclass
class RecalledCandidate:
    quote: HistoricalQuote
    score: int
    cross_customer: bool
    unreviewed_risk: bool


def desensitizeCandidate(candidate: RecalledCandidate) -> dict:
    quote = candidate.quote
    return {
        "id": quote.id,
        "product_name": quote.product_name or "",
        "spec_summary": quote.spec_summary or "",
        "qty": str(quote.qty) if quote.qty is not None else None,
        "currency": quote.currency,
        "unit_price": str(quote.unit_price) if quote.unit_price is not None else None,
        "quote_date": quote.quote_date.isoformat() if quote.quote_date else None,
        "extract_confidence": quote.extract_confidence,
        "review_status": quote.review_status,
        "cross_customer": candidate.cross_customer,
        "unreviewed_risk": candidate.unreviewed_risk,
        "score": candidate.score,
    }


def recallDiagnostics(
    *,
    product_name: str = "",
    spec_summary: str = "",
    qty: Decimal | None = None,
    customer_id: int | None = None,
) -> dict:
    reasons: list[str] = []
    pool_qs = HistoricalQuote.objects.filter(
        review_status__in=[
            HistoricalQuote.ReviewStatus.APPROVED,
            HistoricalQuote.ReviewStatus.PENDING,
        ]
    )
    status_pool = pool_qs.count()
    medium_high = pool_qs.filter(
        extract_confidence__in=[
            HistoricalQuote.ExtractConfidence.MEDIUM,
            HistoricalQuote.ExtractConfidence.HIGH,
        ]
    ).count()
    if medium_high == 0:
        reasons.append("no_medium_high")

    quality_pool = eligibleHistoricalQuotesQs().count()
    if medium_high > 0 and quality_pool == 0:
        reasons.append("quality_filtered")

    tokens = _tokens(product_name, spec_summary)
    after_keyword = 0
    if quality_pool > 0:
        qs = eligibleHistoricalQuotesQs()
        if tokens:
            q_obj = Q()
            for token in tokens:
                q_obj |= Q(product_name__icontains=token) | Q(spec_summary__icontains=token)
            after_keyword = qs.filter(q_obj).count()
        elif product_name or spec_summary:
            text = (product_name or spec_summary).strip()
            after_keyword = (
                qs.filter(Q(product_name__icontains=text) | Q(spec_summary__icontains=text)).count()
                if text
                else 0
            )
        else:
            reasons.append("empty_inquiry")
        if quality_pool > 0 and after_keyword == 0 and "empty_inquiry" not in reasons:
            reasons.append("no_keyword_hit")

    if not reasons and quality_pool == 0:
        reasons.append("no_eligible_pool")

    return {
        "status_pool": status_pool,
        "medium_high_pool": medium_high,
        "eligible_pool": quality_pool,
        "after_keyword": after_keyword,
        "tokens": tokens[:12],
        "customer_id": customer_id,
        "qty": str(qty) if qty is not None else None,
        "reasons": reasons,
    }


def recallHistoricalQuotes(
    *,
    product_name: str = "",
    spec_summary: str = "",
    qty: Decimal | None = None,
    customer_id: int | None = None,
    limit: int = CANDIDATE_LIMIT,
) -> list[RecalledCandidate]:
    tokens = _tokens(product_name, spec_summary)
    qs = eligibleHistoricalQuotesQs().select_related("historical_order")

    if tokens:
        q_obj = Q()
        for token in tokens:
            q_obj |= Q(product_name__icontains=token) | Q(spec_summary__icontains=token)
        qs = qs.filter(q_obj)
    elif product_name or spec_summary:
        text = (product_name or spec_summary).strip()
        if text:
            qs = qs.filter(Q(product_name__icontains=text) | Q(spec_summary__icontains=text))
    else:
        return []

    pool = list(qs.order_by("-quote_date", "-id")[: max(limit * 5, 50)])
    scored: list[RecalledCandidate] = []
    name_l = (product_name or "").lower()
    spec_l = (spec_summary or "").lower()
    raw_tokens = set(re.findall(r"[A-Za-z0-9\u4e00-\u9fff\uac00-\ud7a3]{2,}", f"{product_name} {spec_summary}"))
    alias_only = {t.lower() for t in tokens} - {t.lower() for t in raw_tokens}

    for quote in pool:
        if not passesQualityGate(quote):
            continue
        score = 0
        q_name = (quote.product_name or "").lower()
        q_spec = (quote.spec_summary or "").lower()
        for token in tokens:
            tl = token.lower()
            hit_name = tl in q_name
            hit_spec = tl in q_spec
            bonus = 1 if tl in alias_only else 0
            if hit_name:
                score += 3 + bonus
            if hit_spec:
                score += 2 + bonus
        if name_l and name_l in q_name:
            score += 5
        if spec_l and spec_l in q_spec:
            score += 4

        if qty is not None and quote.qty is not None and qty > 0:
            rel = abs(Decimal(quote.qty) - Decimal(qty)) / Decimal(qty)
            if rel <= QTY_REL_TOLERANCE:
                score += 3
            elif rel <= Decimal("1"):
                score += 1

        order = quote.historical_order
        same_customer = bool(customer_id and order and order.customer_id == customer_id)
        if same_customer:
            score += 6
        if quote.review_status == HistoricalQuote.ReviewStatus.APPROVED:
            score += 4
        if quote.extract_confidence == HistoricalQuote.ExtractConfidence.HIGH:
            score += 2
        elif quote.extract_confidence == HistoricalQuote.ExtractConfidence.MEDIUM:
            score += 1
        if quote.currency == HistoricalQuote.Currency.KRW:
            score += 2

        if score <= 0:
            continue

        scored.append(
            RecalledCandidate(
                quote=quote,
                score=score,
                cross_customer=bool(customer_id) and not same_customer,
                unreviewed_risk=quote.review_status != HistoricalQuote.ReviewStatus.APPROVED,
            )
        )

    scored.sort(key=lambda item: (-item.score, -(item.quote.id or 0)))

    if customer_id:
        same = [c for c in scored if not c.cross_customer]
        cross = [c for c in scored if c.cross_customer]
        ordered = same + cross
    else:
        ordered = scored

    return ordered[:limit]
