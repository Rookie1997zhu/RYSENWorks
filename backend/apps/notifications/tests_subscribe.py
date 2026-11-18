from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import WechatBinding
from apps.catalog.models import Customer
from apps.notifications.models import Notification, WechatSubscribeGrant
from apps.notifications.tasks import push_subscribe_message
from apps.orders.models import Order

User = get_user_model()


@override_settings(
    CACHES={
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "subscribe-test",
        }
    },
    WECHAT_SUBSCRIBE_TMPL_COMMENT="tmpl-comment",
    WECHAT_SUBSCRIBE_TMPL_UPLOAD="tmpl-upload",
    WECHAT_SUBSCRIBE_TMPL_ADVANCE="tmpl-advance",
)
class WechatSubscribeTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.actor = User.objects.create_user(username="actor", password="pass123", role="purchase")
        self.recipient = User.objects.create_user(
            username="recipient",
            password="pass123",
            role="warehouse",
            first_name="张三",
        )
        WechatBinding.objects.create(user=self.recipient, openid="openid-recipient")
        self.client.force_authenticate(user=self.recipient)
        self.customer = Customer.objects.create(name="UNION")
        self.order = Order.objects.create(
            order_no="RY-001",
            name="测试订单",
            customer=self.customer,
            created_by=self.actor,
            delivery_date=timezone.localdate(),
        )

    def test_subscribe_get_requires_binding(self):
        unbound = User.objects.create_user(username="nobind", password="pass123", role="admin")
        client = APIClient()
        client.force_authenticate(user=unbound)
        res = client.get("/api/notifications/wechat/subscribe/")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["code"], "WECHAT_NOT_BOUND")

    def test_subscribe_post_increments_remaining(self):
        res = self.client.post(
            "/api/notifications/wechat/subscribe/",
            {"accepted": ["comment", "upload"]},
            format="json",
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["code"], "OK")
        templates = {item["key"]: item["remaining"] for item in res.data["data"]["templates"]}
        self.assertEqual(templates["comment"], 1)
        self.assertEqual(templates["upload"], 1)
        self.assertEqual(templates["advance"], 0)

    @patch("apps.notifications.tasks.send_subscribe_message")
    def test_push_excludes_actor_and_requires_remaining(self, mock_send):
        mock_send.return_value = (True, 0, "")
        WechatBinding.objects.create(user=self.actor, openid="openid-actor")
        WechatSubscribeGrant.objects.create(
            user=self.recipient,
            template_key=WechatSubscribeGrant.TemplateKey.COMMENT,
            remaining=1,
        )
        WechatSubscribeGrant.objects.create(
            user=self.actor,
            template_key=WechatSubscribeGrant.TemplateKey.COMMENT,
            remaining=1,
        )
        notification = Notification.objects.create(
            order=self.order,
            stage=Order.Stage.PURCHASE,
            event_type=Notification.EventType.COMMENT,
            summary="你好",
            actor=self.actor,
        )
        push_subscribe_message(notification.pk)
        self.assertEqual(mock_send.call_count, 1)
        grant = WechatSubscribeGrant.objects.get(user=self.recipient, template_key="comment")
        self.assertEqual(grant.remaining, 0)

    @patch("apps.notifications.tasks.send_subscribe_message")
    def test_push_zero_remaining_skips_send(self, mock_send):
        notification = Notification.objects.create(
            order=self.order,
            stage=Order.Stage.PURCHASE,
            event_type=Notification.EventType.COMMENT,
            summary="你好",
            actor=self.actor,
        )
        push_subscribe_message(notification.pk)
        mock_send.assert_not_called()

    @patch("apps.notifications.tasks.send_subscribe_message")
    def test_push_43101_clears_remaining(self, mock_send):
        mock_send.return_value = (False, 43101, "user refuse")
        WechatSubscribeGrant.objects.create(
            user=self.recipient,
            template_key=WechatSubscribeGrant.TemplateKey.COMMENT,
            remaining=1,
        )
        notification = Notification.objects.create(
            order=self.order,
            stage=Order.Stage.PURCHASE,
            event_type=Notification.EventType.COMMENT,
            summary="你好",
            actor=self.actor,
        )
        push_subscribe_message(notification.pk)
        grant = WechatSubscribeGrant.objects.get(user=self.recipient, template_key="comment")
        self.assertEqual(grant.remaining, 0)

    @patch("apps.notifications.services.enqueue_app_push")
    @patch("apps.notifications.services.enqueue_subscribe_push")
    def test_create_notification_enqueues_comment(self, mock_enqueue, mock_app_push):
        from apps.notifications.services import create_notification

        with self.captureOnCommitCallbacks(execute=True):
            notification = create_notification(
                order=self.order,
                stage=Order.Stage.PURCHASE,
                event_type="comment",
                actor=self.actor,
                summary="测试留言",
            )
        mock_enqueue.assert_called_once_with(notification.pk)
        mock_app_push.assert_called_once_with(notification.pk)

    @patch("apps.notifications.services.enqueue_app_push")
    @patch("apps.notifications.services.enqueue_subscribe_push")
    def test_create_notification_skips_rollback(self, mock_enqueue, mock_app_push):
        from apps.notifications.services import create_notification

        with self.captureOnCommitCallbacks(execute=True):
            create_notification(
                order=self.order,
                stage=Order.Stage.PURCHASE,
                event_type="rollback",
                actor=self.actor,
                summary="回档",
            )
        mock_enqueue.assert_not_called()
        mock_app_push.assert_not_called()
