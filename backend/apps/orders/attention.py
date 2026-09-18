"""订单交期 / 节点临期与逾期判定（纯查询，无副作用）。

提醒引擎与看板接口共用本模块，避免两处各写一套口径。
"""

from __future__ import annotations

from datetime import date, timedelta

from django.db.models import QuerySet

from apps.orders.models import Order, OrderMilestone

LEVEL_OVERDUE = "overdue"
LEVEL_TODAY = "today"
LEVEL_SOON = "soon"


def activeOrderQuerySet(base_qs: QuerySet | None = None) -> QuerySet:
    """未完成订单。无 is_done 字段，只能按阶段判断。"""
    qs = base_qs if base_qs is not None else Order.objects.all()
    return qs.exclude(current_stage=Order.Stage.DONE)


def offsetDays(target_date: date, today: date) -> int:
    """正数=还剩几天，0=今天，负数=已逾期几天。"""
    return (target_date - today).days


def attentionLevel(offset: int) -> str:
    if offset < 0:
        return LEVEL_OVERDUE
    if offset == 0:
        return LEVEL_TODAY
    return LEVEL_SOON


def deliveryAttentionQuerySet(
    today: date,
    ahead_days: int,
    base_qs: QuerySet | None = None,
) -> QuerySet:
    """交期 <= today + ahead_days 的未完成订单（含全部逾期，无下界）。"""
    end = today + timedelta(days=max(0, int(ahead_days)))
    return (
        activeOrderQuerySet(base_qs)
        .filter(delivery_date__lte=end)
        .select_related("customer")
        .order_by("delivery_date", "id")
    )


def otherDeliveryQuerySet(
    today: date,
    ahead_days: int,
    base_qs: QuerySet | None = None,
) -> QuerySet:
    """交期 > today + ahead_days 的未完成订单（远期，不在交期关注窗口内）。"""
    end = today + timedelta(days=max(0, int(ahead_days)))
    return (
        activeOrderQuerySet(base_qs)
        .filter(delivery_date__gt=end)
        .select_related("customer")
        .order_by("delivery_date", "id")
    )


def milestoneAttentionQuerySet(
    today: date,
    ahead_days: int,
    overdue_days: int,
    base_qs: QuerySet | None = None,
) -> QuerySet:
    """未完成节点，date 落在同一窗口，且所属订单未完成。"""
    start = today - timedelta(days=max(0, int(overdue_days)))
    end = today + timedelta(days=max(0, int(ahead_days)))
    order_qs = activeOrderQuerySet(base_qs)
    return (
        OrderMilestone.objects.filter(
            is_done=False,
            date__gte=start,
            date__lte=end,
            order_id__in=order_qs.values("id"),
        )
        .select_related("order", "order__customer")
        .order_by("date", "id")
    )


def countDeliveryByLevel(
    today: date,
    ahead_days: int,
    base_qs: QuerySet | None = None,
) -> dict[str, int]:
    """按紧急度统计交期关注单量（独立 count，不受明细 limit 影响）。"""
    qs = deliveryAttentionQuerySet(today, ahead_days, base_qs=base_qs)
    soon_end = today + timedelta(days=max(0, int(ahead_days)))
    return {
        "delivery_overdue": qs.filter(delivery_date__lt=today).count(),
        "delivery_today": qs.filter(delivery_date=today).count(),
        "delivery_soon": qs.filter(delivery_date__gt=today, delivery_date__lte=soon_end).count(),
    }


def countMilestoneByLevel(
    today: date,
    ahead_days: int,
    overdue_days: int,
    base_qs: QuerySet | None = None,
) -> dict[str, int]:
    qs = milestoneAttentionQuerySet(today, ahead_days, overdue_days, base_qs=base_qs)
    soon_end = today + timedelta(days=max(0, int(ahead_days)))
    return {
        "milestone_overdue": qs.filter(date__lt=today).count(),
        "milestone_soon": qs.filter(date__gte=today, date__lte=soon_end).count(),
    }
