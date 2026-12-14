"""订单列表的阶段与交期下拉筛选。在页签范围内进一步收窄，未知值忽略。"""

from datetime import timedelta

from django.utils import timezone

from apps.orders.models import Order

WEEK_DAYS = 7


def applyListFilters(qs, params, *, allow_material: bool):
    phase = (params.get("phase") or "").strip()
    if phase in Order.Stage.values:
        qs = qs.filter(current_stage=phase)

    due = (params.get("due") or "").strip()
    today = timezone.localdate()
    week_end = today + timedelta(days=WEEK_DAYS)
    ranges = {
        "attention": {"delivery_date__lte": week_end},
        "overdue": {"delivery_date__lt": today},
        "today": {"delivery_date": today},
        "week": {"delivery_date__gt": today, "delivery_date__lte": week_end},
    }
    if due in ranges:
        return qs.exclude(current_stage=Order.Stage.DONE).filter(**ranges[due])
    if due == "material_short" and allow_material:
        from apps.material_arrivals.services import materialShortOrderNorms, systemOrderNorm

        return (
            qs.exclude(current_stage=Order.Stage.DONE)
            .annotate(_short_norm=systemOrderNorm())
            .filter(_short_norm__in=materialShortOrderNorms())
        )
    return qs
