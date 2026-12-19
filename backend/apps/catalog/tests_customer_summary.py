from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.orders.models import Order

User = get_user_model()


class CustomerActiveOrderCountTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="admin", password="pass123", role="admin")
        self.busy = Customer.objects.create(name="BUSY")
        self.idle = Customer.objects.create(name="IDLE")
        self.makeOrder("A-1", Order.Stage.ORDER)
        self.makeOrder("A-2", Order.Stage.SHIPPING)
        self.makeOrder("A-3", Order.Stage.DONE)
        self.makeOrder("S-1", Order.Stage.ORDER, order_type=Order.OrderType.SAMPLE)

    def makeOrder(self, order_no, stage, **extra):
        return Order.objects.create(
            order_no=order_no,
            customer=self.busy,
            created_by=self.admin,
            current_stage=stage,
            delivery_date=date(2026, 12, 31),
            **extra,
        )

    def test_list_counts_unfinished_non_sample_orders(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.get("/api/customers/")
        self.assertEqual(res.status_code, 200)
        counts = {item["name"]: item["active_order_count"] for item in res.data["data"]["items"]}
        self.assertEqual(counts, {"BUSY": 2, "IDLE": 0})

    def test_customer_account_gets_no_count(self):
        portal = User.objects.create_user(
            username="portal", password="pass123", role="customer", customer=self.busy
        )
        self.client.force_authenticate(user=portal)
        res = self.client.get("/api/customers/")
        self.assertEqual(res.status_code, 200)
        self.assertNotIn("active_order_count", res.data["data"]["items"][0])
