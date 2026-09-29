from apps.orders.models import OrderStageTransition


def recordStageTransition(*, order, from_stage: str, to_stage: str, kind: str, actor):
    return OrderStageTransition.objects.create(
        order=order,
        from_stage=from_stage or "",
        to_stage=to_stage,
        kind=kind,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
    )
