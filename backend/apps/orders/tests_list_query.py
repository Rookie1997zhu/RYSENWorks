from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.material_arrivals.models import ArrivalRow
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

    def test_stage_ready_only_unfinished_material_ready(self):
        today = timezone.localdate()
        ready_active = Order.objects.create(
            order_no="RY-READY",
            name="未完成齐料",
            customer=self.customer,
            created_by=self.user,
            delivery_date=today,
            current_stage=Order.Stage.PRODUCTION,
        )
        short_active = Order.objects.create(
            order_no="RY-SHORT",
            name="未完成缺料",
            customer=self.customer,
            created_by=self.user,
            delivery_date=today,
            current_stage=Order.Stage.PURCHASE,
        )
        ready_done = Order.objects.create(
            order_no="RY-READY-DONE",
            name="已完成齐料",
            customer=self.customer,
            created_by=self.user,
            delivery_date=today,
            current_stage=Order.Stage.DONE,
        )
        ready_shipping = Order.objects.create(
            order_no="RY-READY-SHIP",
            name="生产完成齐料",
            customer=self.customer,
            created_by=self.user,
            delivery_date=today,
            current_stage=Order.Stage.SHIPPING,
        )
        ArrivalRow.objects.create(
            customer_order_no="RY-READY",
            part_name="垫片",
            order_qty="10.0000",
            delivered_qty="10.0000",
            status=ArrivalRow.Status.COMPLETE,
            row_no=1,
        )
        ArrivalRow.objects.create(
            customer_order_no="RY-SHORT",
            part_name="螺丝",
            order_qty="10.0000",
            delivered_qty="2.0000",
            status=ArrivalRow.Status.PARTIAL,
            row_no=1,
        )
        ArrivalRow.objects.create(
            customer_order_no="RY-READY-DONE",
            part_name="纸箱",
            order_qty="5.0000",
            delivered_qty="5.0000",
            status=ArrivalRow.Status.COMPLETE,
            row_no=1,
        )
        ArrivalRow.objects.create(
            customer_order_no="RY-READY-SHIP",
            part_name="标签",
            order_qty="8.0000",
            delivered_qty="8.0000",
            status=ArrivalRow.Status.COMPLETE,
            row_no=1,
        )

        res = self.client.get("/api/orders/", {"stage": "ready"})
        self.assertEqual(res.status_code, 200, res.data)
        ids = {item["id"] for item in res.data["data"]["items"]}
        self.assertEqual(ids, {ready_active.id})
        self.assertNotIn(short_active.id, ids)
        self.assertNotIn(ready_done.id, ids)
        self.assertNotIn(ready_shipping.id, ids)
        self.assertNotIn(self.active_order.id, ids)
        self.assertNotIn(self.done_order.id, ids)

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

    def test_stage_production_complete_filter(self):
        shipping = Order.objects.create(
            order_no="RY-SHIP",
            name="出货中",
            customer=self.customer,
            created_by=self.user,
            delivery_date=timezone.localdate(),
            current_stage=Order.Stage.SHIPPING,
        )
        production = Order.objects.create(
            order_no="RY-PROD",
            name="生产中",
            customer=self.customer,
            created_by=self.user,
            delivery_date=timezone.localdate(),
            current_stage=Order.Stage.PRODUCTION,
        )
        res = self.client.get("/api/orders/", {"stage": "production_complete"})
        self.assertEqual(res.status_code, 200, res.data)
        ids = {item["id"] for item in res.data["data"]["items"]}
        self.assertEqual(ids, {shipping.id})
        self.assertNotIn(production.id, ids)
        self.assertNotIn(self.done_order.id, ids)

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

    def test_ordering_by_order_no_asc(self):
        res = self.client.get("/api/orders/", {"ordering": "order_no"})
        self.assertEqual(res.status_code, 200)
        nos = [item["order_no"] for item in res.data["data"]["items"]]
        self.assertEqual(nos, ["RY-ACTIVE", "RY-DONE"])

    def test_ordering_by_order_no_desc(self):
        res = self.client.get("/api/orders/", {"ordering": "-order_no"})
        self.assertEqual(res.status_code, 200)
        nos = [item["order_no"] for item in res.data["data"]["items"]]
        self.assertEqual(nos, ["RY-DONE", "RY-ACTIVE"])

    def test_ordering_invalid_field_ignored(self):
        res = self.client.get("/api/orders/", {"ordering": "customer__name"})
        self.assertEqual(res.status_code, 200)
        ids = {item["id"] for item in res.data["data"]["items"]}
        self.assertEqual(ids, {self.active_order.id, self.done_order.id})

    def test_customer_role_cannot_see_others(self):
        other = Customer.objects.create(name="OTHER")
        Order.objects.create(
            order_no="RY-OTHER",
            name="他人订单",
            customer=other,
            created_by=self.user,
            delivery_date=timezone.localdate(),
            current_stage=Order.Stage.ORDER,
        )
        customer_user = User.objects.create_user(
            username="cust",
            password="pass123",
            role="customer",
            customer=self.customer,
        )
        self.client.force_authenticate(user=customer_user)
        res = self.client.get("/api/orders/", {"search": "OTHER"})
        self.assertEqual(res.status_code, 200)
        ids = [item["id"] for item in res.data["data"]["items"]]
        self.assertEqual(ids, [])
