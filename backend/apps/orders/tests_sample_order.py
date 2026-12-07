from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.material_arrivals.models import ArrivalRow
from apps.notifications.models import Notification
from apps.orders.models import Order

User = get_user_model()


class SampleOrderVisibilityTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="sample-admin", password="pass", role="admin")
        self.purchase = User.objects.create_user(username="sample-buy", password="pass", role="purchase")
        self.warehouse = User.objects.create_user(username="sample-wh", password="pass", role="warehouse")
        self.customer = Customer.objects.create(name="SAMPLE-CUST")
        today = timezone.localdate()
        self.production = Order.objects.create(
            order_no="RY-PROD-1",
            name="生产单",
            customer=self.customer,
            created_by=self.admin,
            delivery_date=today,
            current_stage=Order.Stage.PURCHASE,
            order_type=Order.OrderType.PRODUCTION,
        )
        self.sample_active = Order.objects.create(
            order_no="RY-SAMPLE-A",
            name="样品未完成",
            customer=self.customer,
            created_by=self.admin,
            delivery_date=today,
            current_stage=Order.Stage.ORDER,
            order_type=Order.OrderType.SAMPLE,
            sample_cost="12.50",
            sample_shipping_fee="3.00",
            sample_currency="CNY",
        )
        self.sample_done = Order.objects.create(
            order_no="RY-SAMPLE-D",
            name="样品已完成",
            customer=self.customer,
            created_by=self.admin,
            delivery_date=today,
            current_stage=Order.Stage.DONE,
            order_type=Order.OrderType.SAMPLE,
        )
        ArrivalRow.objects.create(
            customer_order_no="RY-SAMPLE-A",
            part_name="样品件",
            order_qty="1.0000",
            delivered_qty="1.0000",
            status=ArrivalRow.Status.COMPLETE,
            row_no=1,
        )
        Notification.objects.create(
            order=self.sample_active,
            stage=Order.Stage.PRODUCTION,
            event_type=Notification.EventType.COMMENT,
            summary="样品留言",
            actor=self.admin,
            recipient=None,
        )

    def _client(self, user):
        client = APIClient()
        client.force_authenticate(user=user)
        return client

    def test_admin_can_create_sample(self):
        client = self._client(self.admin)
        res = client.post(
            "/api/orders/",
            {
                "customer": self.customer.id,
                "order_no": "RY-SAMPLE-NEW",
                "name": "新样品",
                "delivery_date": str(timezone.localdate()),
                "order_type": "sample",
                "sample_cost": "20.00",
                "sample_shipping_fee": "5.50",
                "sample_currency": "cny",
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        data = res.data["data"]
        self.assertEqual(data["order_type"], "sample")
        self.assertIsNone(data.get("end_customer"))
        self.assertEqual(data.get("requirement") or "", "")
        self.assertEqual(data["current_stage"], "order")
        self.assertEqual(str(data["sample_cost"]), "20.00")
        self.assertEqual(str(data["sample_shipping_fee"]), "5.50")
        self.assertEqual(data["sample_currency"], "CNY")

    def test_sample_advance_order_to_done(self):
        client = self._client(self.purchase)
        res = client.post(f"/api/orders/{self.sample_active.id}/advance/")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["data"]["current_stage"], "done")

    def test_sample_advance_rejects_non_order_stage(self):
        self.sample_active.current_stage = Order.Stage.PURCHASE
        self.sample_active.save(update_fields=["current_stage", "updated_at"])
        client = self._client(self.admin)
        res = client.post(f"/api/orders/{self.sample_active.id}/advance/")
        self.assertEqual(res.status_code, 400, res.data)
        self.assertEqual(res.data["code"], "SAMPLE_STAGE_NOT_ALLOWED")

    def test_sample_rollback_done_to_order(self):
        client = self._client(self.admin)
        res = client.post(f"/api/orders/{self.sample_done.id}/rollback/")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["data"]["current_stage"], "order")

    def test_sample_complete_production_rejected(self):
        client = self._client(self.admin)
        res = client.post(f"/api/orders/{self.sample_active.id}/complete-production/")
        self.assertEqual(res.status_code, 400, res.data)
        self.assertEqual(res.data["code"], "SAMPLE_STAGE_NOT_ALLOWED")

    def test_warehouse_cannot_create_sample(self):
        client = self._client(self.warehouse)
        res = client.post(
            "/api/orders/",
            {
                "customer": self.customer.id,
                "order_no": "RY-SAMPLE-BAD",
                "name": "越权样品",
                "delivery_date": str(timezone.localdate()),
                "order_type": "sample",
            },
            format="json",
        )
        self.assertEqual(res.status_code, 400, res.data)

    def test_production_tabs_exclude_sample(self):
        client = self._client(self.admin)
        for stage in ("active", "ready", "production_complete", "done"):
            res = client.get("/api/orders/", {"stage": stage})
            self.assertEqual(res.status_code, 200, res.data)
            ids = {item["id"] for item in res.data["data"]["items"]}
            self.assertNotIn(self.sample_active.id, ids)
            self.assertNotIn(self.sample_done.id, ids)
        active = client.get("/api/orders/", {"stage": "active"})
        active_ids = {item["id"] for item in active.data["data"]["items"]}
        self.assertIn(self.production.id, active_ids)
        done = client.get("/api/orders/", {"stage": "done"})
        done_ids = {item["id"] for item in done.data["data"]["items"]}
        self.assertNotIn(self.sample_done.id, done_ids)

    def test_sample_tabs(self):
        client = self._client(self.purchase)
        active = client.get("/api/orders/", {"stage": "sample_active"})
        self.assertEqual(active.status_code, 200, active.data)
        active_ids = {item["id"] for item in active.data["data"]["items"]}
        self.assertEqual(active_ids, {self.sample_active.id})

        done = client.get("/api/orders/", {"stage": "sample_done"})
        self.assertEqual(done.status_code, 200, done.data)
        done_ids = {item["id"] for item in done.data["data"]["items"]}
        self.assertEqual(done_ids, {self.sample_done.id})

    def test_warehouse_cannot_see_sample_orders(self):
        client = self._client(self.warehouse)
        listing = client.get("/api/orders/")
        self.assertEqual(listing.status_code, 200, listing.data)
        ids = {item["id"] for item in listing.data["data"]["items"]}
        self.assertIn(self.production.id, ids)
        self.assertNotIn(self.sample_active.id, ids)
        self.assertNotIn(self.sample_done.id, ids)

        detail = client.get(f"/api/orders/{self.sample_active.id}/")
        self.assertEqual(detail.status_code, 404)

        sample_tab = client.get("/api/orders/", {"stage": "sample_active"})
        self.assertEqual(sample_tab.status_code, 200)
        self.assertEqual(sample_tab.data["data"]["items"], [])

    def test_warehouse_notifications_exclude_sample(self):
        client = self._client(self.warehouse)
        res = client.get("/api/notifications/")
        self.assertEqual(res.status_code, 200, res.data)
        summaries = [item["summary"] for item in res.data["data"]["items"]]
        self.assertNotIn("样品留言", summaries)

    def test_warehouse_arrivals_exclude_sample(self):
        client = self._client(self.warehouse)
        res = client.get("/api/material-arrivals/")
        self.assertEqual(res.status_code, 200, res.data)
        nos = {item["customer_order_no"] for item in res.data["data"]["items"]}
        self.assertNotIn("RY-SAMPLE-A", nos)

    def test_workspace_summary_excludes_sample(self):
        client = self._client(self.admin)
        res = client.get("/api/orders/workspace-summary/")
        self.assertEqual(res.status_code, 200, res.data)
        overview = res.data["data"]["overview"]
        # 仅生产活跃单计入在手（样品未完成被排除）
        self.assertEqual(overview["total_active"], 1)
