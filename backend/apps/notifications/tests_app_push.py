from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.notifications.models import AppPushDevice, Notification
from apps.notifications.tasks import push_app_message
from apps.orders.models import Order

User = get_user_model()


class AppPushDeviceApiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="alice", password="pass123", role="purchase")
        self.other = User.objects.create_user(username="bob", password="pass123", role="warehouse")
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def test_register_requires_auth(self):
        anon = APIClient()
        res = anon.post(
            "/api/notifications/push-devices/",
            {"client_id": "cid-1", "platform": "android"},
            format="json",
        )
        # 未登录：项目可能返回 401 或 403
        self.assertIn(res.status_code, (401, 403))

    def test_register_upserts_and_binds_current_user(self):
        res = self.client.post(
            "/api/notifications/push-devices/",
            {"client_id": "cid-shared", "platform": "android", "app_version": "1.0.0"},
            format="json",
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["code"], "OK")
        device = AppPushDevice.objects.get(client_id="cid-shared")
        self.assertEqual(device.user_id, self.user.id)
        self.assertTrue(device.is_active)

        other_client = APIClient()
        other_client.force_authenticate(user=self.other)
        res2 = other_client.post(
            "/api/notifications/push-devices/",
            {"client_id": "cid-shared", "platform": "android"},
            format="json",
        )
        self.assertEqual(res2.status_code, 200)
        device.refresh_from_db()
        self.assertEqual(device.user_id, self.other.id)

    def test_unregister_only_own_device(self):
        AppPushDevice.objects.create(user=self.user, client_id="cid-alice", platform="android")
        AppPushDevice.objects.create(user=self.other, client_id="cid-bob", platform="android")

        res = self.client.delete(
            "/api/notifications/push-devices/",
            {"client_id": "cid-bob"},
            format="json",
        )
        self.assertEqual(res.status_code, 404)
        self.assertTrue(AppPushDevice.objects.get(client_id="cid-bob").is_active)

        res_ok = self.client.delete(
            "/api/notifications/push-devices/",
            {"client_id": "cid-alice"},
            format="json",
        )
        self.assertEqual(res_ok.status_code, 200)
        self.assertFalse(AppPushDevice.objects.get(client_id="cid-alice").is_active)


@override_settings(
    UNIPUSH_ENABLED=True,
    UNIPUSH_APPID="appid",
    UNIPUSH_APPKEY="appkey",
    UNIPUSH_MASTER_SECRET="secret",
)
class AppPushTaskTests(TestCase):
    def setUp(self):
        self.actor = User.objects.create_user(username="actor", password="pass123", role="purchase")
        self.recipient = User.objects.create_user(username="recipient", password="pass123", role="warehouse")
        self.customer = Customer.objects.create(name="UNION")
        self.order = Order.objects.create(
            order_no="RY-PUSH-001",
            name="推送订单",
            customer=self.customer,
            created_by=self.actor,
            delivery_date=timezone.localdate(),
        )
        self.device = AppPushDevice.objects.create(
            user=self.recipient,
            client_id="cid-recipient",
            platform="android",
            is_active=True,
        )

    @patch("apps.notifications.tasks.send_unicast_notification")
    def test_push_app_message_sends_to_active_device(self, mock_send):
        mock_send.return_value = (True, "")
        note = Notification.objects.create(
            order=self.order,
            stage="order",
            event_type="comment",
            summary="有人留言了",
            actor=self.actor,
        )
        push_app_message(note.id)
        mock_send.assert_called_once()
        kwargs = mock_send.call_args.kwargs
        self.assertEqual(kwargs["client_id"], "cid-recipient")
        self.assertEqual(kwargs["payload"]["order_id"], self.order.id)

    @patch("apps.notifications.tasks.send_unicast_notification")
    def test_push_skips_when_disabled(self, mock_send):
        with override_settings(UNIPUSH_ENABLED=False):
            note = Notification.objects.create(
                order=self.order,
                stage="order",
                event_type="comment",
                summary="有人留言了",
                actor=self.actor,
            )
            push_app_message(note.id)
        mock_send.assert_not_called()

    @patch("apps.notifications.services.enqueue_app_push")
    @patch("apps.notifications.services.enqueue_subscribe_push")
    def test_create_notification_enqueues_app_push(self, mock_wx, mock_app):
        from apps.notifications.services import create_notification

        with self.captureOnCommitCallbacks(execute=True):
            create_notification(
                order=self.order,
                stage="order",
                event_type="mention",
                actor=self.actor,
                summary="提到你",
                recipient=self.recipient,
            )
        mock_wx.assert_called_once()
        mock_app.assert_called_once()
