from datetime import date
from decimal import Decimal

from .models import Employee, Expense, MonthlyPay, MonthlySales
from .tests_base import AccountingTestCase

URL = "/api/accounting/summary/"


class SummaryTests(AccountingTestCase):
    def _sales(self, year, month, amount, cost="0"):
        MonthlySales.objects.create(year=year, month=month, sales_amount=Decimal(amount), sales_cost=Decimal(cost))

    def _get(self, year=2026):
        res = self.client.get(URL, {"year": year})
        self.assertEqual(res.status_code, 200, getattr(res, "data", res))
        return res.data["data"]

    def test_month_formulas(self):
        self._sales(2026, 3, "1000", "400")
        for group, amount in (("management", "100"), ("production", "50")):
            employee = Employee.objects.create(name=group, group=group)
            MonthlyPay.objects.create(employee=employee, year=2026, month=3, amount=Decimal(amount), group=group)
        for category, amount in (("rent", "30"), ("sample", "20"), ("defect", "10"), ("other", "5")):
            Expense.objects.create(category=category, spent_on=date(2026, 3, 5), description="x", amount=Decimal(amount))
        data = self._get()
        march = data["months"][2]
        self.assertEqual(
            (march["labor"], march["total_cost"], march["profit"], march["has_sales"]),
            ("150.00", "615.00", "385.00", True),
        )
        self.assertEqual(data["totals"]["total_cost"], "615.00")
        self.assertEqual(len(data["months"]), 12)
        self.assertFalse(data["months"][0]["has_sales"])

    def test_yoy_same_months_only(self):
        self._sales(2026, 1, "200")
        self._sales(2025, 1, "100")
        self._sales(2025, 2, "900")
        self.assertEqual(self._get()["yoy"]["sales"], "1.0000")

    def test_yoy_null_without_previous(self):
        self._sales(2026, 1, "200")
        self.assertEqual(self._get()["yoy"], {"sales": None, "profit": None})

    def test_profit_yoy_with_negative_previous(self):
        self._sales(2025, 1, "0", "100")
        self._sales(2026, 1, "50")
        self.assertEqual(self._get()["yoy"]["profit"], "1.5000")

    def test_admin_only_and_bad_year(self):
        self.assertEqual(self.client.get(URL, {"year": "x"}).status_code, 400)
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.get(URL, {"year": 2026}).status_code, 403)
