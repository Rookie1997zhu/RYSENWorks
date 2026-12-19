from django.db.models import Max
from django.utils import timezone

from apps.notifications.models import Notification
from apps.notifications.services import create_notification
from apps.orders.models import Order, OrderStageTransition


def resolveOrderScopeUser(user):
    """Bot 账号落到 owner；其它账号原样返回。"""
    if user is None:
        return None
    try:
        from apps.bots.services import effectiveOwner, isBotUser

        if isBotUser(user):
            return effectiveOwner(user)
    except Exception:
        pass
    return user


def userCanSeeSampleOrders(user) -> bool:
    scope = resolveOrderScopeUser(user)
    role = getattr(scope, "role", None) if scope is not None else None
    return role in ("admin", "purchase")


def canManageSampleOrderFiles(user, order, stage: str) -> bool:
    """样品单仅 order 阶段文件区：admin/purchase 可上传管理。"""
    if getattr(order, "order_type", None) != Order.OrderType.SAMPLE:
        return False
    if stage != Order.Stage.ORDER:
        return False
    return userCanSeeSampleOrders(user)


def completedDates(orders):
    """处于“完成”阶段的订单 → 最近一次点完成的日期。回档过的不算。"""
    ids = [o.id for o in orders if o.current_stage == Order.Stage.DONE]
    rows = (
        OrderStageTransition.objects.filter(order_id__in=ids, to_stage=Order.Stage.DONE)
        .values("order_id")
        .annotate(at=Max("created_at"))
        .order_by()
    )
    return {row["order_id"]: timezone.localdate(row["at"]) for row in rows}


def excludeSampleOrders(qs):
    return qs.exclude(order_type=Order.OrderType.SAMPLE)


def applySampleOrderVisibility(qs, user):
    """非管理员/采购看不到样品单。"""
    if userCanSeeSampleOrders(user):
        return qs
    return excludeSampleOrders(qs)


def sampleOrderNorms():
    """样品单 order_no 归一化集合，供来料等按单号排除。"""
    from apps.material_arrivals.services import systemOrderNorm

    return list(
        Order.objects.filter(order_type=Order.OrderType.SAMPLE)
        .annotate(_norm=systemOrderNorm())
        .values_list("_norm", flat=True)
    )


def excludeSampleArrivalRows(qs, user):
    """无样品可见权限时，排除关联样品单号的来料行。"""
    if userCanSeeSampleOrders(user):
        return qs
    norms = sampleOrderNorms()
    if not norms:
        return qs
    from apps.material_arrivals.services import arrivalOrderNorm

    return qs.annotate(_sample_hide_norm=arrivalOrderNorm()).exclude(_sample_hide_norm__in=norms)


def recordStageTransition(*, order, from_stage: str, to_stage: str, kind: str, actor):
    return OrderStageTransition.objects.create(
        order=order,
        from_stage=from_stage or "",
        to_stage=to_stage,
        kind=kind,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
    )


def _advanceOrderStageIfAhead(*, order, stage: str, actor, summary: str) -> bool:
    """Advance current_stage to stage only when it is ahead. Never roll back."""
    if getattr(order, "order_type", None) == Order.OrderType.SAMPLE:
        return False
    if order.current_stage == Order.Stage.DONE:
        return False
    if stage not in Order.STAGE_FLOW or stage == Order.Stage.DONE:
        return False

    prev = order.current_stage
    prev_idx = Order.STAGE_FLOW.index(prev) if prev in Order.STAGE_FLOW else -1
    next_idx = Order.STAGE_FLOW.index(stage)
    if next_idx <= prev_idx:
        return False

    order.current_stage = stage
    order.save(update_fields=["current_stage", "updated_at"])
    recordStageTransition(
        order=order,
        from_stage=prev,
        to_stage=stage,
        kind=OrderStageTransition.Kind.ADVANCE,
        actor=actor,
    )
    create_notification(
        order=order,
        stage=prev,
        event_type=Notification.EventType.ADVANCE,
        actor=actor,
        summary=summary,
    )
    return True


def syncOrderStageFromUpload(*, order, stage: str, actor) -> bool:
    """Advance current_stage to the upload stage only when it is ahead. Never roll back on upload."""
    stage_labels = dict(Order.Stage.choices)
    actor_name = getattr(actor, "username", "") or "系统"
    to_label = stage_labels.get(stage, stage)
    return _advanceOrderStageIfAhead(
        order=order,
        stage=stage,
        actor=actor,
        summary=f"{actor_name} 上传文件后订单进入{to_label}阶段",
    )


def syncOrderStageFromProductionActivity(*, order, actor) -> bool:
    """产量报工或质检创建后，仅当当前阶段早于 production 时推进到生产。"""
    actor_name = getattr(actor, "username", "") or "系统"
    return _advanceOrderStageIfAhead(
        order=order,
        stage=Order.Stage.PRODUCTION,
        actor=actor,
        summary=f"{actor_name} 填报生产数据后订单进入生产阶段",
    )


def orderArrivalsIncomplete(order_no: str) -> bool | None:
    """来料未齐判定。None=无来料行；True=有行且未全部 complete；False=全部 complete。"""
    from apps.material_arrivals.services import arrivalStatusForOrderNo

    stats = arrivalStatusForOrderNo(order_no)
    if not stats or not stats.get("total"):
        return None
    return int(stats["complete"] or 0) < int(stats["total"] or 0)


def computeShortageInProduction(order) -> bool:
    """来料未齐且同时存在产量报工与质检记录。"""
    if not order.production_reports.exists():
        return False
    if not order.quality_inspections.exists():
        return False
    incomplete = orderArrivalsIncomplete(order.order_no)
    return incomplete is True
