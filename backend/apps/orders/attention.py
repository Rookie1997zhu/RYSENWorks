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


BORDER_OVERDUE = "overdue"
BORDER_DUE_SOON = "due_soon"
BORDER_EARLY_SHIP = "early_ship"
DUE_SOON_DAYS = 5


def borderTone(*, delivery_date, today, current_stage, had_delivery_overdue, shipping_entered_date=None) -> str:
    """订单列表边框色：红 > 绿 > 橙 > 无。"""
    offset = offsetDays(delivery_date, today)
    if had_delivery_overdue or (current_stage != Order.Stage.DONE and offset < 0):
        return BORDER_OVERDUE
    if (
        current_stage in (Order.Stage.SHIPPING, Order.Stage.DONE)
        and shipping_entered_date is not None
        and shipping_entered_date < delivery_date
    ):
        return BORDER_EARLY_SHIP
    if current_stage != Order.Stage.DONE and 0 < offset <= DUE_SOON_DAYS:
        return BORDER_DUE_SOON
    return ""


def markDeliveryOverdueFlags(orders, today: date) -> None:
    """未完成且已逾期则置 had_delivery_overdue=True（只升不降）。"""
    ids = [
        order.id
        for order in orders
        if order.current_stage != Order.Stage.DONE
        and order.delivery_date < today
        and not order.had_delivery_overdue
    ]
    if not ids:
        return
    Order.objects.filter(id__in=ids).update(had_delivery_overdue=True)
    id_set = set(ids)
    for order in orders:
        if order.id in id_set:
            order.had_delivery_overdue = True


def shippingEnteredDateMap(order_ids) -> dict[int, date]:
    """批量取各单首次进入 shipping 的日期。"""
    if not order_ids:
        return {}
    from django.db.models import Min

    from apps.orders.models import OrderStageTransition

    rows = (
        OrderStageTransition.objects.filter(
            order_id__in=order_ids,
            to_stage=Order.Stage.SHIPPING,
        )
        .values("order_id")
        .annotate(first_at=Min("created_at"))
    )
    result = {}
    for row in rows:
        first_at = row.get("first_at")
        if first_at is None:
            continue
        result[row["order_id"]] = first_at.date() if hasattr(first_at, "date") else first_at
    return result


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
