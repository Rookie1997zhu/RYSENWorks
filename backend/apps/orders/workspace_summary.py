"""第 2 期工作台数字汇总。

冻结口径（范围 A：仅数字卡，不含天气/休假墙；流程双状态延期）：
- 总发注 / 分母：未完成订单（current_stage != done）
- 本周订单：created_at 落在本自然周（周一～周日，本地时区）
- 本周金额：每单取「优先 confirmed、否则最新 id」的一张 PI，行 qty×unit_price 合计；仅 Admin 下发
- 采购完成：未完成且 current_stage ∈ warehouse|production|shipping
- 仓库完成：来料按客户订单号汇总后 partial=0 且 pending=0，且已关联系统订单
- 出货四格：复用交期 attention（ahead=7）
- 生产中：stage=production；生产完成（代理）：stage=shipping
- QC：有对应 kind 记录的未完成订单数 / 相关阶段未完成订单数
- 审批：休假=当天仍在假的已通过休假/病假；待审=pending；完成=approved|rejected（Admin 可见）
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal, ROUND_HALF_UP
from types import SimpleNamespace

from django.db.models import Count, F, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.approvals.models import ApprovalRequest
from apps.material_arrivals.models import ArrivalRow
from apps.material_arrivals.services import unread_count
from apps.material_arrivals.views import groupArrivalOrders
from apps.orders.attention import activeOrderQuerySet, countDeliveryByLevel
from apps.orders.models import Order, OrderQualityInspection
from apps.orders.services import completedDates, excludeSampleOrders
from apps.proformas.models import ProformaInvoice, ProformaInvoiceItem

PAST_PURCHASE_STAGES = (
    Order.Stage.WAREHOUSE,
    Order.Stage.PRODUCTION,
    Order.Stage.SHIPPING,
)
QC_INCOMING_STAGES = (
    Order.Stage.WAREHOUSE,
    Order.Stage.PRODUCTION,
    Order.Stage.SHIPPING,
)
QC_FINISHED_STAGES = (
    Order.Stage.PRODUCTION,
    Order.Stage.SHIPPING,
)
SHIPPING_AHEAD_DAYS = 7


def naturalWeekBounds(today: date) -> tuple[date, date]:
    week_start = today - timedelta(days=today.weekday())
    week_end = week_start + timedelta(days=6)
    return week_start, week_end


def _localDayRange(day: date):
    start = timezone.make_aware(datetime.combine(day, time.min))
    end = timezone.make_aware(datetime.combine(day + timedelta(days=1), time.min))
    return start, end


def _rate(numerator: int, denominator: int) -> float | None:
    if denominator <= 0:
        return None
    return round(100.0 * numerator / denominator, 2)


def pickLatestPiIds(order_ids: list[int]) -> list[int]:
    """每单一张 PI：有 confirmed 用最新 confirmed，否则用最新任意。"""
    if not order_ids:
        return []
    rows = list(
        ProformaInvoice.objects.filter(order_id__in=order_ids)
        .values("id", "order_id", "status")
        .order_by("order_id", "-id")
    )
    latest_any: dict[int, int] = {}
    latest_confirmed: dict[int, int] = {}
    for row in rows:
        oid = row["order_id"]
        if oid not in latest_any:
            latest_any[oid] = row["id"]
        if (
            row["status"] == ProformaInvoice.Status.CONFIRMED
            and oid not in latest_confirmed
        ):
            latest_confirmed[oid] = row["id"]
    result = []
    for oid in set(latest_any) | set(latest_confirmed):
        result.append(latest_confirmed.get(oid) or latest_any[oid])
    return result


def sumPiAmount(pi_ids: list[int]) -> Decimal:
    if not pi_ids:
        return Decimal("0.00")
    total = (
        ProformaInvoiceItem.objects.filter(proforma_id__in=pi_ids)
        .aggregate(
            total=Coalesce(
                Sum(F("quantity") * F("unit_price")),
                Decimal("0"),
            )
        )
        .get("total")
        or Decimal("0")
    )
    return Decimal(total).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def buildDeliveryPerformance(base_qs) -> dict:
    """累计交期实绩：已完成订单按完成日对比交货日。"""
    # base_qs 带 select_related，不能再 .only；取三列轻量行即可
    orders = [
        SimpleNamespace(**row)
        for row in excludeSampleOrders(base_qs).values("id", "current_stage", "delivery_date")
    ]
    done_on = completedDates(orders)
    early = on_time = late = 0
    for order in orders:
        shipped = done_on.get(order.id)
        if shipped is None or order.delivery_date is None:
            continue
        if shipped < order.delivery_date:
            early += 1
        elif shipped == order.delivery_date:
            on_time += 1
        else:
            late += 1
    completed = early + on_time + late
    return {
        "total_orders": len(orders),
        "completed": completed,
        "early": early,
        "on_time": on_time,
        "late": late,
        "achievement_rate": _rate(early + on_time, completed),
    }


def _orderAmounts(order_ids: list[int]) -> dict[int, Decimal]:
    """每单取一张 PI（口径同 pickLatestPiIds）的金额。"""
    pi_ids = pickLatestPiIds(order_ids)
    if not pi_ids:
        return {}
    pi_order = dict(
        ProformaInvoice.objects.filter(id__in=pi_ids).values_list("id", "order_id")
    )
    totals = (
        ProformaInvoiceItem.objects.filter(proforma_id__in=pi_ids)
        .values("proforma_id")
        .annotate(total=Sum(F("quantity") * F("unit_price")))
        .order_by()
    )
    return {
        pi_order[row["proforma_id"]]: Decimal(row["total"] or 0) for row in totals
    }


def _money(value: Decimal) -> str:
    return str(Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _addMonths(day: date, delta: int) -> date:
    index = day.year * 12 + (day.month - 1) + delta
    return date(index // 12, index % 12 + 1, 1)


def buildAmountAnalysis(base_qs, today: date) -> dict:
    """管理员经营分析：累计 / 本月 / 本周订单金额 + 近 6 个月（按下单日分月）。"""
    rows = list(excludeSampleOrders(base_qs).values_list("id", "created_at"))
    amounts = _orderAmounts([oid for oid, _ in rows])
    week_start, week_end = naturalWeekBounds(today)
    month_first = today.replace(day=1)
    first_month = _addMonths(month_first, -5)
    by_month = {_addMonths(first_month, i).strftime("%Y-%m"): Decimal("0") for i in range(6)}
    total = month = week = Decimal("0")
    for order_id, created_at in rows:
        amount = amounts.get(order_id)
        if not amount:
            continue
        day = timezone.localdate(created_at)
        total += amount
        if day >= month_first and day.year == today.year and day.month == today.month:
            month += amount
        if week_start <= day <= week_end:
            week += amount
        key = day.strftime("%Y-%m")
        if key in by_month:
            by_month[key] += amount
    return {
        "total": _money(total),
        "month": _money(month),
        "week": _money(week),
        "months": [{"month": key, "amount": _money(val)} for key, val in by_month.items()],
    }


def buildWorkspaceSummary(*, base_qs, user, today: date | None = None) -> dict:
    today = today or timezone.localdate()
    week_start, week_end = naturalWeekBounds(today)
    active_qs = activeOrderQuerySet(base_qs)
    active_ids = list(active_qs.values_list("id", flat=True))
    active_count = len(active_ids)

    week_start_dt, _ = _localDayRange(week_start)
    _, week_end_exclusive = _localDayRange(week_end)
    week_qs = base_qs.filter(
        created_at__gte=week_start_dt,
        created_at__lt=week_end_exclusive,
    )
    week_order_ids = list(week_qs.values_list("id", flat=True))
    week_order_count = len(week_order_ids)

    purchase_complete = active_qs.filter(
        current_stage__in=PAST_PURCHASE_STAGES
    ).count()

    arrival_grouped = groupArrivalOrders(ArrivalRow.objects.all())
    linked_active = arrival_grouped.filter(
        order_id__isnull=False,
        order_id__in=active_ids,
    )
    warehouse_complete = linked_active.filter(partial=0, pending=0).count()
    warehouse_linked_total = linked_active.count()
    partial_count = linked_active.filter(partial__gt=0).count()
    open_linked = linked_active.filter(Q(partial__gt=0) | Q(pending__gt=0)).count()

    delivery = countDeliveryByLevel(today, SHIPPING_AHEAD_DAYS, base_qs=base_qs)
    shipping_total = (
        delivery["delivery_overdue"]
        + delivery["delivery_today"]
        + delivery["delivery_soon"]
    )

    incoming_qc_done = (
        OrderQualityInspection.objects.filter(
            order_id__in=active_ids,
            kind=OrderQualityInspection.Kind.INCOMING,
        )
        .values("order_id")
        .distinct()
        .count()
    )
    finished_qc_done = (
        OrderQualityInspection.objects.filter(
            order_id__in=active_ids,
            kind=OrderQualityInspection.Kind.FINISHED,
        )
        .values("order_id")
        .distinct()
        .count()
    )
    incoming_qc_total = active_qs.filter(
        current_stage__in=QC_INCOMING_STAGES
    ).count()
    finished_qc_total = active_qs.filter(
        current_stage__in=QC_FINISHED_STAGES
    ).count()
    production_in_progress = active_qs.filter(
        current_stage=Order.Stage.PRODUCTION
    ).count()
    production_complete = active_qs.filter(
        current_stage=Order.Stage.SHIPPING
    ).count()

    is_admin = bool(getattr(user, "role", None) == "admin")
    overview = {
        "total_active": active_count,
        "week_order_count": week_order_count,
        "purchase_complete_count": purchase_complete,
        "purchase_complete_rate": _rate(purchase_complete, active_count),
        "warehouse_complete_count": warehouse_complete,
        "warehouse_complete_rate": _rate(warehouse_complete, active_count),
        "active_denominator": active_count,
    }
    # 本周订单金额：只有管理员和采购能看
    if getattr(user, "role", None) in ("admin", "purchase"):
        overview["week_order_amount"] = str(sumPiAmount(pickLatestPiIds(week_order_ids)))

    payload = {
        "delivery_performance": buildDeliveryPerformance(base_qs),
        "as_of": today.isoformat(),
        "week_start": week_start.isoformat(),
        "week_end": week_end.isoformat(),
        "overview": overview,
        "shipping": {
            "overdue": delivery["delivery_overdue"],
            "today": delivery["delivery_today"],
            "soon": delivery["delivery_soon"],
            "total": shipping_total,
            "ahead_days": SHIPPING_AHEAD_DAYS,
        },
        "materials": {
            "purchase_complete": purchase_complete,
            "purchase_total": active_count,
            "warehouse_complete": warehouse_complete,
            "warehouse_linked_total": warehouse_linked_total,
            "partial_count": partial_count,
            "partial_open_total": open_linked,
            "arrival_updates": unread_count(user) if user is not None else 0,
        },
        "production_qc": {
            "incoming_qc_done": incoming_qc_done,
            "incoming_qc_total": incoming_qc_total,
            "finished_qc_done": finished_qc_done,
            "finished_qc_total": finished_qc_total,
            "production_in_progress": production_in_progress,
            "production_complete": production_complete,
        },
    }

    if getattr(user, "role", None) in ("admin", "purchase"):
        payload["amount_analysis"] = buildAmountAnalysis(base_qs, today)

    if is_admin:
        leave_count = ApprovalRequest.objects.filter(
            form_type__in=[
                ApprovalRequest.FormType.LEAVE,
                ApprovalRequest.FormType.SICK_LEAVE,
            ],
            status=ApprovalRequest.Status.APPROVED,
            start_date__lte=today,
            end_date__gte=today,
        ).count()
        approval_agg = ApprovalRequest.objects.aggregate(
            todo=Count(
                "id",
                filter=Q(status=ApprovalRequest.Status.PENDING),
            ),
            done=Count(
                "id",
                filter=Q(
                    status__in=[
                        ApprovalRequest.Status.APPROVED,
                        ApprovalRequest.Status.REJECTED,
                    ]
                ),
            ),
        )
        payload["approvals"] = {
            "leave": leave_count,
            "todo": approval_agg["todo"] or 0,
            "done": approval_agg["done"] or 0,
        }

    return payload
