from django.db import transaction

from apps.notifications.models import Notification
from apps.notifications.tasks import enqueue_subscribe_push


def create_notification(*, order, stage, event_type, actor, summary, attachment=None, comment=None):
    notification = Notification.objects.create(
        order=order,
        stage=stage,
        event_type=event_type,
        summary=summary,
        actor=actor,
        attachment=attachment,
        comment=comment,
    )
    if event_type in ("comment", "upload", "advance"):
        notification_id = notification.pk
        transaction.on_commit(lambda: enqueue_subscribe_push(notification_id))
    return notification
