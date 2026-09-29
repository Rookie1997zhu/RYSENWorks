from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.orders.models import Order

User = get_user_model()


@override_settings(
    REMINDER_ATTENTION_AHEAD_DAYS=7,
    REMINDER_ATTENTION_OVERDUE_DAYS=30,
)
class OtherDeliveryApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="od_admin", password="pass", role="admin")
        self.customer = Customer.objects.create(name="OtherDelivery C1")
        self.customer_user = User.objects.create_user(
            username="od_cust",
            password="pass",
            role="customer",
            customer=self.customer,
        )
        self.today = timezone.localdate()
        self.overdue_old = Order.objects.create(
            order_no="OD-OVERDUE-40",
            name="逾期40天",
            customer=self.customer,
            customer_seq=1,
            delivery_date=self.today - timedelta(days=40),
            start_date=self.today - timedelta(days=60),
            current_stage=Order.Stage.WAREHOUSE,
            created_by=self.admin,
        )
        self.in_window = Order.objects.create(
            order_no="OD-SOON",
            name="窗口内",
            customer=self.customer,
            customer_seq=2,
            delivery_date=self.today + timedelta(days=3),
            start_date=self.today,
            current_stage=Order.Stage.ORDER,
            created_by=self.admin,
        )
        self.far_a = Order.objects.create(
            order_no="OD-FAR-A",
            name="远期A",
            customer=self.customer,
            customer_seq=3,
            delivery_date=self.today + timedelta(days=10),
            start_date=self.today,
            current_stage=Order.Stage.PURCHASE,
            created_by=self.admin,
        )
        self.far_b = Order.objects.create(
            order_no="OD-FAR-B",
            name="远期B",
            customer=self.customer,
            customer_seq=4,
            delivery_date=self.today + timedelta(days=20),
            start_date=self.today,
            current_stage=Order.Stage.WAREHOUSE,
            created_by=self.admin,
        )
        self.done_far = Order.objects.create(
            order_no="OD-DONE",
            name="已完成远期",
            customer=self.customer,
            customer_seq=5,
            delivery_date=self.today + timedelta(days=15),
            start_date=self.today,
            current_stage=Order.Stage.DONE,
            created_by=self.admin,
        )
        self.client.force_authenticate(user=self.admin)

    def test_attention_includes_old_overdue(self):
        with mock.patch("apps.orders.views.timezone.localdate", return_value=self.today):
            res = self.client.get("/api/orders/attention/", {"limit": 50})
        self.assertEqual(res.status_code, 200, res.data)
        data = res.data["data"]
        self.assertEqual(data["summary"]["delivery_overdue"], 1)
        delivery_nos = [item["order_no"] for item in data["delivery"]]
        self.assertIn("OD-OVERDUE-40", delivery_nos)
        self.assertIn("OD-SOON", delivery_nos)
        self.assertNotIn("OD-FAR-A", delivery_nos)

    def test_other_delivery_only_future_beyond_window(self):
        with mock.patch("apps.orders.views.timezone.localdate", return_value=self.today):
            res = self.client.get("/api/orders/other-delivery/", {"page_size": 20})
        self.assertEqual(res.status_code, 200, res.data)
        data = res.data["data"]
        self.assertIn("items", data)
        self.assertIn("pagination", data)
        nos = [item["order_no"] for item in data["items"]]
        self.assertEqual(nos, ["OD-FAR-A", "OD-FAR-B"])
        self.assertEqual(data["pagination"]["count"], 2)
        self.assertNotIn("OD-DONE", nos)
        self.assertNotIn("OD-OVERDUE-40", nos)
        self.assertNotIn("OD-SOON", nos)
        self.assertEqual(data["items"][0]["offset_days"], 10)
        self.assertEqual(data["items"][1]["offset_days"], 20)

    def test_other_delivery_pagination(self):
        with mock.patch("apps.orders.views.timezone.localdate", return_value=self.today):
            res = self.client.get("/api/orders/other-delivery/", {"page": 1, "page_size": 1})
        self.assertEqual(res.status_code, 200, res.data)
        data = res.data["data"]
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["items"][0]["order_no"], "OD-FAR-A")
        self.assertEqual(data["pagination"]["count"], 2)
        self.assertEqual(data["pagination"]["page_size"], 1)
        self.assertEqual(data["pagination"]["total_pages"], 2)

        with mock.patch("apps.orders.views.timezone.localdate", return_value=self.today):
            res2 = self.client.get("/api/orders/other-delivery/", {"page": 2, "page_size": 1})
        self.assertEqual(res2.status_code, 200, res2.data)
        self.assertEqual(res2.data["data"]["items"][0]["order_no"], "OD-FAR-B")

    def test_attention_plus_other_equals_active(self):
        with mock.patch("apps.orders.views.timezone.localdate", return_value=self.today):
            att = self.client.get("/api/orders/attention/", {"limit": 200})
            other = self.client.get("/api/orders/other-delivery/", {"page_size": 100})
        self.assertEqual(att.status_code, 200)
        self.assertEqual(other.status_code, 200)
        delivery_ids = {item["order_id"] for item in att.data["data"]["delivery"]}
        other_ids = {item["order_id"] for item in other.data["data"]["items"]}
        self.assertFalse(delivery_ids & other_ids)
        backlog_total = sum(row["count"] for row in att.data["data"]["stage_backlog"])
        self.assertEqual(len(delivery_ids) + other.data["data"]["pagination"]["count"], backlog_total)

    def test_cover_image_url(self):
        with mock.patch("apps.orders.views.timezone.localdate", return_value=self.today):
            empty = self.client.get("/api/orders/other-delivery/", {"page_size": 20})
        self.assertEqual(empty.status_code, 200, empty.data)
        by_no = {item["order_no"]: item for item in empty.data["data"]["items"]}
        self.assertEqual(by_no["OD-FAR-A"]["cover_image_url"], "")

        self.far_a.image_html = '<p><img src="https://cdn.example/far-a.png"></p>'
        self.far_a.save(update_fields=["image_html", "updated_at"])
        with mock.patch("apps.orders.views.timezone.localdate", return_value=self.today):
            filled = self.client.get("/api/orders/other-delivery/", {"page_size": 20})
        self.assertEqual(filled.status_code, 200, filled.data)
        by_no = {item["order_no"]: item for item in filled.data["data"]["items"]}
        self.assertEqual(by_no["OD-FAR-A"]["cover_image_url"], "https://cdn.example/far-a.png")
        self.assertEqual(by_no["OD-FAR-B"]["cover_image_url"], "")

    def test_customer_forbidden(self):
        self.client.force_authenticate(user=self.customer_user)
        res = self.client.get("/api/orders/other-delivery/")
        self.assertEqual(res.status_code, 403)
        self.assertEqual(res.data["code"], "AUTH_FORBIDDEN")
