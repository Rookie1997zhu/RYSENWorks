from django.db import transaction

from apps.notifications.models import Notification
from apps.notifications.tasks import enqueue_subscribe_push


def create_notification(
    *,
    order,
    stage,
    event_type,
    actor,
    summary,
    attachment=None,
    comment=None,
    recipient=None,
):
    notification = Notification.objects.create(
        order=order,
        stage=stage,
        event_type=event_type,
        summary=summary,
        actor=actor,
        recipient=recipient,
        attachment=attachment,
        comment=comment,
    )
    if event_type in ("comment", "upload", "advance", "mention", "reply"):
        notification_id = notification.pk
        transaction.on_commit(lambda: enqueue_subscribe_push(notification_id))
    return notification


def create_mention_notifications(*, order, stage, actor, comment, mentioned_users, exclude_user_ids=None):
    """Create one directed mention notification per mentioned user (excluding actor)."""
    from apps.orders.serializers import user_display_name

    exclude = set(exclude_user_ids or [])
    exclude.add(actor.pk)
    actor_name = user_display_name(actor) or actor.username
    order_no = order.order_no or str(order.pk)
    summary = f"{actor_name} 在订单 {order_no} 的留言中提到了你"
    created = []
    for user in mentioned_users:
        if not user or user.pk in exclude:
            continue
        created.append(
            create_notification(
                order=order,
                stage=stage,
                event_type=Notification.EventType.MENTION,
                actor=actor,
                summary=summary,
                comment=comment,
                recipient=user,
            )
        )
    return created


def create_reply_notification(*, order, stage, actor, comment, parent_author):
    """Directed reply notification to parent comment author (skip self-reply)."""
    if not parent_author or parent_author.pk == actor.pk:
        return None
    from apps.orders.serializers import user_display_name

    actor_name = user_display_name(actor) or actor.username
    order_no = order.order_no or str(order.pk)
    summary = f"{actor_name} 回复了你在订单 {order_no} 的留言"
    return create_notification(
        order=order,
        stage=stage,
        event_type=Notification.EventType.REPLY,
        actor=actor,
        summary=summary,
        comment=comment,
        recipient=parent_author,
    )
