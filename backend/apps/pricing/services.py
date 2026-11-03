from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from django.db.models import Q
from django.utils import timezone

from apps.pricing.models import (
    ExchangeRateSnapshot,
    PricingCategory,
    PricingRule,
    PricingRuleVersion,
    QuoteDraft,
)


class PricingError(Exception):
    def __init__(self, code: str, message: str, details: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


TWOPLACES = Decimal("0.01")
FOURPLACES = Decimal("0.0001")


def _quantizeMoney(value: Decimal) -> Decimal:
    return value.quantize(TWOPLACES, rounding=ROUND_HALF_UP)


@dataclass
class FormulaResult:
    category: str
    cost_cny: Decimal
    markup_rate: Decimal
    fx_rate_cny_krw: Decimal
    formula_krw: Decimal
    rule_version: PricingRuleVersion
    fx_snapshot: ExchangeRateSnapshot
    calc_payload: dict


def _effectiveVersionsQs(*, category: str, customer_id: int | None, on_date: date | None = None):
    on_date = on_date or timezone.localdate()
    qs = PricingRuleVersion.objects.select_related("rule", "customer").filter(
        is_published=True,
        rule__lifecycle=PricingRule.Lifecycle.PUBLISHED,
        rule__category=category,
    )
    qs = qs.filter(Q(effective_from__isnull=True) | Q(effective_from__lte=on_date))
    qs = qs.filter(Q(effective_to__isnull=True) | Q(effective_to__gte=on_date))
    if customer_id:
        qs = qs.filter(Q(customer_id__isnull=True) | Q(customer_id=customer_id))
    else:
        qs = qs.filter(customer_id__isnull=True)
    return qs


def matchEffectiveRuleVersion(*, category: str, customer_id: int | None = None, on_date: date | None = None) -> PricingRuleVersion:
    if category not in PricingCategory.values:
        raise PricingError("VALIDATION_ERROR", f"无效类别: {category}")

    versions = list(_effectiveVersionsQs(category=category, customer_id=customer_id, on_date=on_date))
    if not versions:
        raise PricingError(
            "PRICING_RULE_NOT_FOUND",
            "无匹配的已发布加成规则",
            details={"category": category, "customer_id": customer_id},
        )

    # Prefer customer-specific over global when both present.
    customer_specific = [v for v in versions if v.customer_id]
    pool = customer_specific or versions
    best_priority = min(v.priority for v in pool)
    top = [v for v in pool if v.priority == best_priority]
    if len(top) > 1:
        raise PricingError(
            "PRICING_RULE_CONFLICT",
            "同优先级存在多条生效规则",
            details={
                "category": category,
                "priority": best_priority,
                "version_ids": [v.id for v in top],
            },
        )
    return top[0]


def resolveActiveFx(*, snapshot_id: int | None = None) -> ExchangeRateSnapshot:
    if snapshot_id:
        snap = ExchangeRateSnapshot.objects.filter(pk=snapshot_id).first()
        if not snap:
            raise PricingError("PRICING_FX_MISSING", "汇率快照不存在")
        if not snap.is_active:
            raise PricingError("PRICING_FX_MISSING", "汇率快照未启用")
        return snap

    snap = (
        ExchangeRateSnapshot.objects.filter(is_active=True, pair=ExchangeRateSnapshot.Pair.CNY_KRW)
        .order_by("-captured_at", "-id")
        .first()
    )
    if not snap:
        raise PricingError("PRICING_FX_MISSING", "无可用的手填汇率快照")
    return snap


def calculateFormula(
    *,
    cost_cny: Decimal,
    category: str,
    customer_id: int | None = None,
    fx_snapshot_id: int | None = None,
    on_date: date | None = None,
) -> FormulaResult:
    if cost_cny is None or cost_cny < 0:
        raise PricingError("VALIDATION_ERROR", "cost_cny 必须为非负数字")

    rule_version = matchEffectiveRuleVersion(category=category, customer_id=customer_id, on_date=on_date)
    fx = resolveActiveFx(snapshot_id=fx_snapshot_id)

    markup = Decimal(rule_version.markup_rate)
    rate = Decimal(fx.rate)
    formula = _quantizeMoney(Decimal(cost_cny) * (Decimal("1") + markup) * rate)

    payload = {
        "formula": "cost_cny * (1 + markup_rate) * fx_rate_cny_krw",
        "cost_cny": str(cost_cny),
        "markup_rate": str(markup),
        "fx_rate_cny_krw": str(rate),
        "formula_krw": str(formula),
        "rule_id": rule_version.rule_id,
        "rule_version_id": rule_version.id,
        "rule_version": rule_version.version,
        "fx_snapshot_id": fx.id,
        "category": category,
        "customer_id": customer_id,
        "extras": {
            "freight": False,
            "tax": False,
            "mold": False,
            "special_packaging": False,
        },
    }
    return FormulaResult(
        category=category,
        cost_cny=Decimal(cost_cny),
        markup_rate=markup,
        fx_rate_cny_krw=rate,
        formula_krw=formula,
        rule_version=rule_version,
        fx_snapshot=fx,
        calc_payload=payload,
    )


def publishRule(rule: PricingRule, *, user=None, change_reason: str = "") -> PricingRuleVersion:
    """Publish the latest draft working copy fields stored on the newest unpublished version,
    or re-publish current_version values as a new version when only head fields changed.
    """
    latest = rule.versions.order_by("-version", "-id").first()
    if latest is None:
        raise PricingError("VALIDATION_ERROR", "规则没有可发布的版本内容")

    if latest.is_published:
        # Create a new version cloning latest published values (no silent mutate).
        next_version_no = latest.version + 1
        new_ver = PricingRuleVersion.objects.create(
            rule=rule,
            version=next_version_no,
            markup_rate=latest.markup_rate,
            cost_basis=latest.cost_basis,
            priority=latest.priority,
            effective_from=latest.effective_from,
            effective_to=latest.effective_to,
            customer=latest.customer,
            notes=latest.notes,
            change_reason=change_reason or "republish",
            is_published=True,
            published_at=timezone.now(),
            published_by=user,
        )
    else:
        latest.is_published = True
        latest.published_at = timezone.now()
        latest.published_by = user
        if change_reason:
            latest.change_reason = change_reason
        latest.save(
            update_fields=[
                "is_published",
                "published_at",
                "published_by",
                "change_reason",
            ]
        )
        new_ver = latest

    rule.lifecycle = PricingRule.Lifecycle.PUBLISHED
    rule.current_version = new_ver
    rule.save(update_fields=["lifecycle", "current_version", "updated_at"])
    return new_ver


def applyCalculationToDraft(draft: QuoteDraft, result: FormulaResult) -> QuoteDraft:
    draft.pricing_rule_version = result.rule_version
    draft.markup_rate = result.markup_rate
    draft.fx_snapshot = result.fx_snapshot
    draft.fx_rate_cny_krw = result.fx_rate_cny_krw
    draft.formula_krw = result.formula_krw
    draft.calc_payload = result.calc_payload
    draft.save(
        update_fields=[
            "pricing_rule_version",
            "markup_rate",
            "fx_snapshot",
            "fx_rate_cny_krw",
            "formula_krw",
            "calc_payload",
            "updated_at",
        ]
    )
    return draft


def assertDraftEditable(draft: QuoteDraft) -> None:
    if draft.status not in {QuoteDraft.Status.DRAFT, QuoteDraft.Status.REJECTED}:
        raise PricingError("PRICING_DRAFT_NOT_EDITABLE", "当前状态不可编辑")
