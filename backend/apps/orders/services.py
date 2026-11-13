from apps.notifications.models import Notification
from apps.notifications.services import create_notification
from apps.orders.models import Order, OrderStageTransition


def recordStageTransition(*, order, from_stage: str, to_stage: str, kind: str, actor):
    return OrderStageTransition.objects.create(
        order=order,
        from_stage=from_stage or "",
        to_stage=to_stage,
        kind=kind,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
    )


def syncOrderStageFromUpload(*, order, stage: str, actor) -> bool:
    """Advance current_stage to the upload stage only when it is ahead. Never roll back on upload."""
    if order.current_stage == Order.Stage.DONE:
        return False
    if stage not in Order.STAGE_FLOW or stage == Order.Stage.DONE:
        return False

    prev = order.current_stage
    prev_idx = Order.STAGE_FLOW.index(prev) if prev in Order.STAGE_FLOW else -1
    next_idx = Order.STAGE_FLOW.index(stage)
    # Earlier or same stage upload: keep current status, file still saved by caller.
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

    stage_labels = dict(Order.Stage.choices)
    actor_name = getattr(actor, "username", "") or "系统"
    to_label = stage_labels.get(stage, stage)
    create_notification(
        order=order,
        stage=prev,
        event_type=Notification.EventType.ADVANCE,
        actor=actor,
        summary=f"{actor_name} 上传文件后订单进入{to_label}阶段",
    )
    return True
