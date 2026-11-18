from django.db import transaction

from apps.notifications.models import Notification
from apps.notifications.tasks import enqueue_app_push, enqueue_subscribe_push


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
        transaction.on_commit(lambda: enqueue_app_push(notification_id))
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
        note = create_notification(
            order=order,
            stage=stage,
            event_type=Notification.EventType.MENTION,
            actor=actor,
            summary=summary,
            comment=comment,
            recipient=user,
        )
        created.append(note)
        _enqueueBotMentionWebhook(
            recipient=user,
            order=order,
            stage=stage,
            actor=actor,
            summary=summary,
            comment=comment,
            notification_id=note.pk,
        )
    return created


def _enqueueBotMentionWebhook(*, recipient, order, stage, actor, summary, comment, notification_id):
    try:
        from apps.bots.models import BotBinding
        from apps.bots.services import enqueueMentionWebhook
    except Exception:
        return
    binding = (
        BotBinding.objects.filter(
            owner_user=recipient,
            is_active=True,
            mention_notify_enabled=True,
        )
        .exclude(notify_webhook_url="")
        .first()
    )
    if not binding:
        return
    payload = {
        "event": "mention",
        "notification_id": notification_id,
        "order_id": order.id,
        "order_no": order.order_no,
        "stage": stage,
        "summary": summary,
        "actor_username": getattr(actor, "username", "") or "",
        "comment_id": getattr(comment, "id", None),
        "recipient_username": getattr(recipient, "username", "") or "",
    }
    from django.db import transaction

    binding_id = binding.id
    transaction.on_commit(lambda: enqueueMentionWebhook(binding_id, payload))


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
