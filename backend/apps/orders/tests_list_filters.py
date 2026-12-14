from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.material_arrivals.models import ArrivalRow
from apps.orders.models import Order

User = get_user_model()


class OrderListFilterTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="f_admin", password="Passw0rd!", role="admin")
        self.customer = Customer.objects.create(name="FilterCo")
        self.client = APIClient()
        self.client.force_authenticate(self.admin)
        today = date.today()
        self._order("LATE", today - timedelta(days=1), Order.Stage.PURCHASE)
        self._order("TODAY", today, Order.Stage.PRODUCTION)
        self._order("WEEK", today + timedelta(days=7), Order.Stage.ORDER)
        self._order("FAR", today + timedelta(days=8), Order.Stage.ORDER)
        self._order("OLD-DONE", today - timedelta(days=5), Order.Stage.DONE)

    def _order(self, no, delivery, stage):
        return Order.objects.create(
            order_no=no,
            customer=self.customer,
            quantity=1,
            delivery_date=delivery,
            start_date=date.today(),
            current_stage=stage,
            created_by=self.admin,
        )

    def _nos(self, **params):
        res = self.client.get("/api/orders/", {"stage": "active", "page_size": 100, **params})
        self.assertEqual(res.status_code, 200, res.data)
        data = res.data["data"]
        rows = data["items"] if "items" in data else data["results"]
        return sorted(row["order_no"] for row in rows)

    def test_phase_narrows_current_tab(self):
        self.assertEqual(self._nos(phase="order"), ["FAR", "WEEK"])
        self.assertEqual(self._nos(phase="purchase"), ["LATE"])

    def test_due_categories(self):
        self.assertEqual(self._nos(due="attention"), ["LATE", "TODAY", "WEEK"])
        self.assertEqual(self._nos(due="overdue"), ["LATE"])
        self.assertEqual(self._nos(due="today"), ["TODAY"])
        self.assertEqual(self._nos(due="week"), ["WEEK"])

    def test_due_never_includes_done(self):
        self.assertEqual(self._nos(stage="done", due="overdue"), [])

    def test_material_short(self):
        for no, status in (("late ", ArrivalRow.Status.PENDING), ("TODAY", ArrivalRow.Status.PARTIAL),
                           ("WEEK", ArrivalRow.Status.COMPLETE), ("OLD-DONE", ArrivalRow.Status.PENDING)):
            ArrivalRow.objects.create(customer_order_no=no, part_name="p", status=status, row_no=1)
        self.assertEqual(self._nos(due="material_short"), ["LATE", "TODAY"])

    def test_unknown_values_ignored(self):
        self.assertEqual(self._nos(due="x", phase="y"), ["FAR", "LATE", "TODAY", "WEEK"])

    def test_customer_cannot_filter_by_material(self):
        buyer = User.objects.create_user(
            username="f_buyer", password="Passw0rd!", role="customer", customer=self.customer
        )
        ArrivalRow.objects.create(customer_order_no="LATE", part_name="p", status="pending", row_no=1)
        self.client.force_authenticate(buyer)
        self.assertEqual(self._nos(due="material_short"), ["FAR", "LATE", "TODAY", "WEEK"])
