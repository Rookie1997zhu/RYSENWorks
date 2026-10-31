from datetime import date, timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.notifications.models import Notification, OrderDateReminderLog
from apps.notifications.reminder_service import sendDateReminders
from apps.notifications.views import notificationsForUser
from apps.orders.attention import attentionLevel, offsetDays
from apps.orders.models import Order, OrderMilestone

User = get_user_model()


class AttentionHelpersTests(TestCase):
    def test_offset_and_level(self):
        today = date(2026, 9, 16)
        self.assertEqual(offsetDays(date(2026, 9, 19), today), 3)
        self.assertEqual(attentionLevel(3), "soon")
        self.assertEqual(attentionLevel(0), "today")
        self.assertEqual(attentionLevel(-2), "overdue")


@override_settings(
    REMINDER_ENABLED=True,
    REMINDER_DELIVERY_OFFSETS=[7, 3, 1, 0],
    REMINDER_MILESTONE_OFFSETS=[3, 1, 0],
    REMINDER_OVERDUE_DAYS=3,
)
class DateReminderServiceTests(TestCase):
    def setUp(self):
        self.customer = Customer.objects.create(name="Reminder C1")
        self.admin = User.objects.create_user(username="rem_admin", password="pass", role="admin")
        self.customer_user = User.objects.create_user(
            username="rem_cust",
            password="pass",
            role="customer",
            customer=self.customer,
        )
        self.today = date(2026, 9, 16)

    def _create_order(self, *, delivery_date, stage=Order.Stage.PURCHASE, seq=1):
        return Order.objects.create(
            order_no=f"88-{seq:03d}",
            customer=self.customer,
            customer_seq=seq,
            delivery_date=delivery_date,
            start_date=self.today,
            current_stage=stage,
            created_by=self.admin,
        )

    def test_delivery_due_idempotent_and_date_change(self):
        order = self._create_order(delivery_date=self.today + timedelta(days=3))
        first = sendDateReminders(today=self.today)
        self.assertEqual(first["created"], 1)
        self.assertEqual(Notification.objects.filter(event_type="delivery_due").count(), 1)

        second = sendDateReminders(today=self.today)
        self.assertEqual(second["created"], 0)
        self.assertEqual(Notification.objects.filter(event_type="delivery_due").count(), 1)

        order.delivery_date = self.today + timedelta(days=1)
        order.save(update_fields=["delivery_date", "updated_at"])
        third = sendDateReminders(today=self.today)
        self.assertEqual(third["created"], 1)
        self.assertEqual(Notification.objects.filter(event_type="delivery_due").count(), 2)

    def test_done_order_and_done_milestone_skipped(self):
        done_order = self._create_order(
            delivery_date=self.today + timedelta(days=3),
            stage=Order.Stage.DONE,
            seq=2,
        )
        active = self._create_order(delivery_date=self.today + timedelta(days=10), seq=3)
        OrderMilestone.objects.create(
            order=active,
            kind=OrderMilestone.Kind.CONFIRM_SAMPLE,
            date=self.today + timedelta(days=3),
            is_done=True,
            done_at=self.today,
            created_by=self.admin,
        )
        result = sendDateReminders(today=self.today)
        self.assertEqual(result["created"], 0)
        self.assertFalse(
            Notification.objects.filter(order=done_order, event_type="delivery_due").exists()
        )

    def test_overdue_unlimited_and_customer_hidden(self):
        in_window = self._create_order(delivery_date=self.today - timedelta(days=2), seq=4)
        far_overdue = self._create_order(delivery_date=self.today - timedelta(days=10), seq=5)
        result = sendDateReminders(today=self.today)
        self.assertEqual(result["created"], 2)
        self.assertTrue(
            Notification.objects.filter(order=in_window, event_type="delivery_due").exists()
        )
        self.assertTrue(
            Notification.objects.filter(order=far_overdue, event_type="delivery_due").exists()
        )

        qs = notificationsForUser(self.customer_user)
        self.assertFalse(qs.filter(event_type="delivery_due").exists())
        staff_qs = notificationsForUser(self.admin)
        self.assertTrue(staff_qs.filter(event_type="delivery_due").exists())

    def test_dry_run_writes_nothing(self):
        self._create_order(delivery_date=self.today + timedelta(days=3), seq=6)
        result = sendDateReminders(today=self.today, dry_run=True)
        self.assertTrue(result["dry_run"])
        self.assertGreaterEqual(result["would_create"], 1)
        self.assertEqual(Notification.objects.count(), 0)
        self.assertEqual(OrderDateReminderLog.objects.count(), 0)

    def test_actor_null_serializer(self):
        self._create_order(delivery_date=self.today + timedelta(days=3), seq=7)
        sendDateReminders(today=self.today)
        client = APIClient()
        client.force_authenticate(self.admin)
        res = client.get("/api/notifications/")
        self.assertEqual(res.status_code, 200)
        items = res.data["data"]["items"]
        due = next(i for i in items if i.get("event_type") == "delivery_due")
        self.assertEqual(due["actor_name"], "系统")
        self.assertIsNone(due["actor"])


@override_settings(
    REMINDER_ATTENTION_AHEAD_DAYS=7,
    REMINDER_ATTENTION_OVERDUE_DAYS=30,
)
class OrderAttentionApiTests(TestCase):
    def setUp(self):
        self.customer = Customer.objects.create(name="Attention C1")
        self.admin = User.objects.create_user(username="att_admin", password="pass", role="admin")
        self.customer_user = User.objects.create_user(
            username="att_cust",
            password="pass",
            role="customer",
            customer=self.customer,
        )
        self.today = timezone.localdate()
        self.order = Order.objects.create(
            order_no="77-001",
            customer=self.customer,
            customer_seq=1,
            delivery_date=self.today + timedelta(days=3),
            start_date=self.today,
            created_by=self.admin,
        )
        OrderMilestone.objects.create(
            order=self.order,
            kind=OrderMilestone.Kind.CHECKPOINT,
            date=self.today - timedelta(days=1),
            title="节点",
            created_by=self.admin,
        )
        self.client = APIClient()

    def test_staff_ok_customer_forbidden(self):
        self.client.force_authenticate(self.admin)
        with mock.patch("apps.orders.views.timezone.localdate", return_value=self.today):
            res = self.client.get("/api/orders/attention/")
        self.assertEqual(res.status_code, 200, res.data)
        data = res.data["data"]
        self.assertEqual(data["summary"]["delivery_soon"], 1)
        self.assertEqual(data["summary"]["milestone_overdue"], 1)
        self.assertIn("ahead_days", data)
        self.assertIn("overdue_days", data)
        self.assertEqual(len(data["delivery"]), 1)
        self.assertEqual(data["delivery"][0]["order_no"], "77-001")

        self.client.force_authenticate(self.customer_user)
        denied = self.client.get("/api/orders/attention/")
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(denied.data["code"], "AUTH_FORBIDDEN")

    def test_cover_image_url(self):
        self.client.force_authenticate(self.admin)
        with mock.patch("apps.orders.views.timezone.localdate", return_value=self.today):
            empty = self.client.get("/api/orders/attention/")
        self.assertEqual(empty.status_code, 200, empty.data)
        self.assertEqual(empty.data["data"]["delivery"][0]["cover_image_url"], "")
        self.assertEqual(empty.data["data"]["milestone"][0]["cover_image_url"], "")

        self.order.image_html = '<p><img src="https://cdn.example/cover.png"></p>'
        self.order.save(update_fields=["image_html", "updated_at"])
        with mock.patch("apps.orders.views.timezone.localdate", return_value=self.today):
            filled = self.client.get("/api/orders/attention/")
        self.assertEqual(filled.status_code, 200, filled.data)
        self.assertEqual(filled.data["data"]["delivery"][0]["cover_image_url"], "https://cdn.example/cover.png")
        self.assertEqual(filled.data["data"]["milestone"][0]["cover_image_url"], "https://cdn.example/cover.png")
