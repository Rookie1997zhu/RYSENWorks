from apps.notifications.models import Notification


def create_notification(*, order, stage, event_type, actor, summary, attachment=None, comment=None):
    return Notification.objects.create(
        order=order,
        stage=stage,
        event_type=event_type,
        summary=summary,
        actor=actor,
        attachment=attachment,
        comment=comment,
    )
