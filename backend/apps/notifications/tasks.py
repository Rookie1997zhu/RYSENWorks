import logging

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import F, Q

from apps.notifications.models import AppPushDevice, Notification, WechatSubscribeGrant
from apps.notifications.unipush import send_unicast_notification, unipushConfigured
from apps.notifications.wechat_subscribe import (
    build_subscribe_page,
    build_subscribe_payload,
    get_configured_subscribe_templates,
    send_subscribe_message,
)

logger = logging.getLogger(__name__)
User = get_user_model()

APP_PUSH_EVENT_TYPES = ("comment", "upload", "advance", "mention", "reply")
INVALID_PUSH_CLIENT_CODES = {"20001", "20001.1"}


def push_subscribe_message(notification_id: int) -> None:
    templates = get_configured_subscribe_templates()
    if not templates:
        logger.info("subscribe push skipped: no template ids configured notification=%s", notification_id)
        return

    notification = (
        Notification.objects.select_related("order", "actor", "attachment", "comment")
        .filter(pk=notification_id)
        .first()
    )
    if notification is None:
        logger.info("subscribe push skipped: notification %s missing", notification_id)
        return

    if notification.event_type not in templates:
        # mention/reply reuse the comment subscribe template
        if not (notification.event_type in ("mention", "reply") and "comment" in templates):
            return

    payload = build_subscribe_payload(notification)
    if payload is None:
        return

    template_key, data = payload
    template_id = templates.get(template_key)
    if not template_id:
        return
    page = build_subscribe_page(notification.order_id)

    recipients = (
        User.objects.filter(is_active=True, wechat_binding__isnull=False)
        .filter(Q(customer__isnull=True) | Q(customer_id=notification.order.customer_id))
        .select_related("wechat_binding")
    )
    if notification.actor_id:
        recipients = recipients.exclude(pk=notification.actor_id)
    if notification.recipient_id:
        recipients = recipients.filter(pk=notification.recipient_id)

    for user in recipients:
        _send_to_user(user, template_key, template_id, page, data)


def _send_to_user(user, template_key: str, template_id: str, page: str, data: dict) -> None:
    openid = user.wechat_binding.openid
    with transaction.atomic():
        grant = (
            WechatSubscribeGrant.objects.select_for_update()
            .filter(user=user, template_key=template_key, remaining__gt=0)
            .first()
        )
        if grant is None:
            return
        WechatSubscribeGrant.objects.filter(pk=grant.pk).update(remaining=F("remaining") - 1)

    ok, errcode, errmsg = send_subscribe_message(
        openid=openid,
        template_id=template_id,
        page=page,
        data=data,
    )
    if ok:
        return

    if errcode == 43101:
        WechatSubscribeGrant.objects.filter(user=user, template_key=template_key).update(remaining=0)
        return

    logger.warning(
        "subscribe push failed user=%s template_key=%s errcode=%s errmsg=%s",
        user.pk,
        template_key,
        errcode,
        errmsg,
    )


def enqueue_subscribe_push(notification_id: int) -> None:
    import django_rq
    from rq import Retry

    queue = django_rq.get_queue("notify")
    queue.enqueue(
        push_subscribe_message,
        notification_id,
        job_timeout=120,
        result_ttl=3600,
        failure_ttl=86400,
        retry=Retry(max=2, interval=[10, 30]),
    )


def _app_push_recipients(notification: Notification):
    recipients = User.objects.filter(is_active=True).filter(
        Q(customer__isnull=True) | Q(customer_id=notification.order.customer_id)
    )
    if notification.actor_id:
        recipients = recipients.exclude(pk=notification.actor_id)
    if notification.recipient_id:
        recipients = recipients.filter(pk=notification.recipient_id)
    return recipients


def push_app_message(notification_id: int) -> None:
    if not unipushConfigured():
        logger.info("app push skipped: unipush disabled notification=%s", notification_id)
        return

    notification = (
        Notification.objects.select_related("order")
        .filter(pk=notification_id)
        .first()
    )
    if notification is None:
        logger.info("app push skipped: notification %s missing", notification_id)
        return
    if notification.event_type not in APP_PUSH_EVENT_TYPES:
        return

    title = "Easy ERP"
    body = (notification.summary or "").strip() or title
    payload = {
        "notification_id": notification.pk,
        "order_id": notification.order_id,
        "event_type": notification.event_type,
    }

    recipient_ids = list(_app_push_recipients(notification).values_list("id", flat=True))
    if not recipient_ids:
        return

    devices = AppPushDevice.objects.filter(user_id__in=recipient_ids, is_active=True)
    for device in devices.iterator():
        ok, err = send_unicast_notification(
            client_id=device.client_id,
            title=title,
            body=body,
            payload=payload,
        )
        if ok:
            continue
        if err in INVALID_PUSH_CLIENT_CODES:
            AppPushDevice.objects.filter(pk=device.pk).update(is_active=False)
            logger.warning(
                "app push deactivated invalid device id=%s client_id=%s err=%s",
                device.pk,
                device.client_id,
                err,
            )


def enqueue_app_push(notification_id: int) -> None:
    import django_rq
    from rq import Retry

    queue = django_rq.get_queue("notify")
    queue.enqueue(
        push_app_message,
        notification_id,
        job_timeout=120,
        result_ttl=3600,
        failure_ttl=86400,
        retry=Retry(max=2, interval=[10, 30]),
    )
