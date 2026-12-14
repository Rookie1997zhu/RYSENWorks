from datetime import date
from decimal import Decimal

from apps.audit.models import AuditLog

from .models import Expense, MonthlySales, OrderLedger, Payment, ShipmentRecord
from .tests_base import AccountingTestCase

BASE = "/api/accounting/"


class SalesTests(AccountingTestCase):
    def _put(self, amount="1000", cost="590", month=3):
        return self.client.put(
            f"{BASE}sales/2026/{month}/", {"sales_amount": amount, "sales_cost": cost, "note": ""}, format="json"
        )

    def _get(self, month=3):
        return self.client.get(f"{BASE}sales/2026/{month}/").data["data"]

    def test_put_sales_creates_then_updates(self):
        self.assertIsNone(self._get()["record"])
        self.assertEqual(self._put().status_code, 200)
        self.assertEqual(self._put("2000").status_code, 200)
        self.assertEqual(MonthlySales.objects.count(), 1)
        self.assertEqual(self._get()["record"]["sales_amount"], "2000.00")
        actions = list(AuditLog.objects.filter(target_type="accounting_sales").order_by("id").values_list("action", flat=True))
        self.assertEqual(actions, ["create", "update"])

    def test_reference_figures(self):
        order = self.makeOrder("REF-1", start_date=date(2026, 3, 2))
        OrderLedger.objects.create(order=order, amount_override=Decimal("300"))
        Payment.objects.create(order=order, paid_on=date(2026, 4, 1), amount=Decimal("100"))
        ShipmentRecord.objects.create(order=order, shipped_on=date(2026, 5, 1), quantity=40)
        march, april, may = (self._get(m)["reference"] for m in (3, 4, 5))
        self.assertEqual((march["order_amount"], march["received"], march["shipped_qty"]), ("300.00", "0.00", 0))
        self.assertEqual(april["received"], "100.00")
        self.assertEqual(may["shipped_qty"], 40)
        self._put()
        self.assertEqual(self._get()["reference"]["gross_margin"], "0.4100")

    def test_gross_margin_zero_sales_is_null(self):
        self.assertIsNone(self._get()["reference"]["gross_margin"])
        self._put("0", "10")
        self.assertIsNone(self._get()["reference"]["gross_margin"])

    def test_bad_month_and_permission(self):
        self.assertEqual(self.client.get(f"{BASE}sales/2026/13/").status_code, 404)
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.get(f"{BASE}sales/2026/3/").status_code, 403)
        self.assertEqual(self._put().status_code, 403)


class ExpenseTests(AccountingTestCase):
    def test_expense_filter_by_month_and_category(self):
        for category, day in (("rent", date(2026, 3, 1)), ("sample", date(2026, 3, 9)), ("rent", date(2026, 4, 1))):
            res = self.client.post(
                f"{BASE}expenses/",
                {"category": category, "spent_on": day.isoformat(), "description": "x", "amount": "10"},
                format="json",
            )
            self.assertEqual(res.status_code, 201, res.data)
        res = self.client.get(f"{BASE}expenses/", {"year": 2026, "month": 3, "category": "rent"})
        self.assertEqual([r["spent_on"] for r in res.data["data"]["items"]], ["2026-03-01"])
        pk = Expense.objects.first().id
        self.assertEqual(self.client.patch(f"{BASE}expenses/{pk}/", {"amount": "12"}, format="json").status_code, 200)
        self.assertEqual(self.client.delete(f"{BASE}expenses/{pk}/").status_code, 200)
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.get(f"{BASE}expenses/", {"year": 2026}).status_code, 403)
