from datetime import date
from decimal import Decimal

from apps.audit.models import AuditLog

from .models import Expense, MonthlySales, OrderLedger, Payment
from .tests_base import AccountingTestCase

BASE = "/api/accounting/"


class SalesTests(AccountingTestCase):
    def _put(self, note="n", month=3):
        return self.client.put(f"{BASE}sales/2026/{month}/", {"note": note}, format="json")

    def _get(self, month=3):
        return self.client.get(f"{BASE}sales/2026/{month}/").data["data"]

    def test_put_note_creates_then_updates(self):
        self.assertIsNone(self._get()["record"])
        self.assertEqual(self._put("a").status_code, 200)
        self.assertEqual(self._put("b").status_code, 200)
        self.assertEqual(MonthlySales.objects.count(), 1)
        self.assertEqual(self._get()["record"]["note"], "b")
        actions = list(AuditLog.objects.filter(target_type="accounting_sales").order_by("id").values_list("action", flat=True))
        self.assertEqual(actions, ["create", "update"])

    def test_empty_month_has_no_orders_and_null_margin(self):
        data = self._get(5)
        self.assertEqual(data["orders"], [])
        self.assertEqual(data["totals"]["sales"], "0.00")
        self.assertIsNone(data["totals"]["margin"])
        self.assertEqual(data["received"], "0.00")

    def test_received_counts_payments_by_paid_month(self):
        order = self.makeOrder("REF-1", start_date=date(2026, 3, 2))
        Payment.objects.create(order=order, amount=Decimal("60"), paid_on=date(2026, 3, 31))
        Payment.objects.create(order=order, amount=Decimal("100"), paid_on=date(2026, 4, 1))
        self.assertEqual((self._get(3)["received"], self._get(4)["received"]), ("60.00", "100.00"))

    def test_bad_month_and_permission(self):
        self.assertEqual(self.client.get(f"{BASE}sales/2026/13/").status_code, 404)
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.get(f"{BASE}sales/2026/3/").status_code, 403)
        self.assertEqual(self._put().status_code, 403)


class ExpenseTests(AccountingTestCase):
    def test_expense_filter_by_month_and_category(self):
        for category, month in (("rent", 3), ("sample", 3), ("rent", 4)):
            res = self.client.post(
                f"{BASE}expenses/",
                {"category": category, "year": 2026, "month": month, "description": "x", "amount": "10"},
                format="json",
            )
            self.assertEqual(res.status_code, 201, res.data)
        res = self.client.get(f"{BASE}expenses/", {"year": 2026, "month": 3, "category": "rent"})
        self.assertEqual([(r["year"], r["month"]) for r in res.data["data"]["items"]], [(2026, 3)])
        for month in (0, 13):
            res = self.client.post(
                f"{BASE}expenses/",
                {"category": "rent", "year": 2026, "month": month, "description": "x", "amount": "10"},
                format="json",
            )
            self.assertEqual(res.status_code, 400, month)
        pk = Expense.objects.first().id
        self.assertEqual(self.client.patch(f"{BASE}expenses/{pk}/", {"amount": "12"}, format="json").status_code, 200)
        self.assertEqual(self.client.delete(f"{BASE}expenses/{pk}/").status_code, 200)
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.get(f"{BASE}expenses/", {"year": 2026}).status_code, 403)
