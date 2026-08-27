from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.orders.models import Order

User = get_user_model()


class OrderListQueryTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username="viewer", password="pass123", role="admin")
        self.client.force_authenticate(user=self.user)
        self.customer = Customer.objects.create(name="UNION")
        today = timezone.localdate()
        self.active_order = Order.objects.create(
            order_no="RY-ACTIVE",
            name="进行中订单",
            customer=self.customer,
            created_by=self.user,
            delivery_date=today,
            current_stage=Order.Stage.PURCHASE,
        )
        self.done_order = Order.objects.create(
            order_no="RY-DONE",
            name="已完成订单",
            customer=self.customer,
            created_by=self.user,
            delivery_date=today,
            current_stage=Order.Stage.DONE,
        )

    def test_search_by_order_no(self):
        res = self.client.get("/api/orders/", {"search": "ACTIVE"})
        self.assertEqual(res.status_code, 200)
        ids = [item["id"] for item in res.data["data"]["items"]]
        self.assertEqual(ids, [self.active_order.id])

    def test_stage_active_filter(self):
        res = self.client.get("/api/orders/", {"stage": "active"})
        self.assertEqual(res.status_code, 200)
        ids = {item["id"] for item in res.data["data"]["items"]}
        self.assertIn(self.active_order.id, ids)
        self.assertNotIn(self.done_order.id, ids)

    def test_stage_done_filter(self):
        res = self.client.get("/api/orders/", {"stage": "done"})
        self.assertEqual(res.status_code, 200)
        ids = [item["id"] for item in res.data["data"]["items"]]
        self.assertEqual(ids, [self.done_order.id])

    def test_invalid_stage_is_ignored(self):
        res = self.client.get("/api/orders/", {"stage": "invalid"})
        self.assertEqual(res.status_code, 200)
        ids = {item["id"] for item in res.data["data"]["items"]}
        self.assertEqual(ids, {self.active_order.id, self.done_order.id})

    def test_no_params_returns_all(self):
        res = self.client.get("/api/orders/")
        self.assertEqual(res.status_code, 200)
        ids = {item["id"] for item in res.data["data"]["items"]}
        self.assertEqual(ids, {self.active_order.id, self.done_order.id})
