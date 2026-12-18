from datetime import date
from decimal import Decimal

from django.db import connection
from django.test.utils import CaptureQueriesContext

from .models import AccountingSettings, Employee, Expense, MonthlyPay, MonthlySales, OrderLedger, Payment, Payout
from .tests_base import AccountingTestCase

URL = "/api/accounting/summary/"


class SummaryTests(AccountingTestCase):
    def _sales(self, year, month, amount, cost="0"):
        order = self.makeOrder(f"S-{year}-{month}-{OrderLedger.objects.count()}", start_date=date(year, month, 5))
        OrderLedger.objects.create(order=order, amount_override=Decimal(amount), cost_override=Decimal(cost))

    def _get(self, year=2026):
        res = self.client.get(URL, {"year": year})
        self.assertEqual(res.status_code, 200, getattr(res, "data", res))
        return res.data["data"]

    def test_month_formulas(self):
        self._sales(2026, 3, "1000", "400")
        MonthlySales.objects.create(year=2026, month=3, sales_amount=Decimal("9999"), sales_cost=Decimal("9999"))
        for group, amount in (("management", "100"), ("production", "200")):
            e = Employee.objects.create(name=group, group=group)
            MonthlyPay.objects.create(employee=e, year=2026, month=3, amount=Decimal(amount), group=group)
        made = {}
        for category, amount in (("social", "50"), ("rent", "30"), ("meal", "20"), ("goods", "999")):
            made[category] = Expense.objects.create(
                category=category, year=2026, month=3, description="x", amount=Decimal(amount),
                settlement="cash" if category == "goods" else "",
            )
        Payout.objects.create(expense=made["rent"], paid_on=date(2026, 4, 2), amount=Decimal("30"), account="public")
        Payout.objects.create(wage_year=2026, wage_month=3, paid_on=date(2026, 4, 10), amount=Decimal("250"),
                              account="public")
        data = self._get()
        march, april = data["months"][2], data["months"][3]
        self.assertEqual(
            (march["sales"], march["sales_cost"], march["labor"], march["total_cost"], march["profit"]),
            ("1000.00", "400.00", "350.00", "800.00", "200.00"),
        )
        self.assertEqual(
            (march["payable"]["due"], march["payable"]["paid"], march["payable"]["unpaid"]),
            ("1399.00", "280.00", "1119.00"),
        )
        self.assertEqual(march["payable"]["unpaid_by"]["payroll"], "50.00")
        self.assertEqual(march["payable"]["unpaid_by"]["goods"], "999.00")
        self.assertEqual(march["payable"]["unpaid_by"]["rent"], "0.00")
        self.assertEqual(
            set(march["payable"]["unpaid_by"]),
            {"goods", "payroll", "social", "rent", "meal", "sample", "defect", "other"},
        )
        self.assertEqual((april["total_cost"], april["payable"]["due"]), ("0.00", "0.00"))  # 4 月付款不改变归属月
        self.assertEqual(april["payable"]["paid"], "0.00")
        self.assertEqual(data["totals"]["total_cost"], "800.00")
        self.assertEqual(data["totals"]["labor"], "350.00")
        self.assertEqual(len(data["months"]), 12)
        self.assertFalse(data["months"][0]["has_sales"])
        self.assertTrue(march["has_sales"])

    def test_monthly_sales_table_ignored(self):
        MonthlySales.objects.create(year=2026, month=1, sales_amount=Decimal("500"), sales_cost=Decimal("100"))
        january = self._get()["months"][0]
        self.assertEqual((january["sales"], january["sales_cost"], january["has_sales"]), ("0.00", "0.00", False))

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

    def test_query_count_does_not_grow(self):
        def count():
            with CaptureQueriesContext(connection) as ctx:
                self._get()
            return len(ctx)

        AccountingSettings.load()  # 设置行第一次读取时才建，先建好免得多算几条查询
        first = Expense.objects.create(category="rent", year=2026, month=1, description="x", amount=Decimal("10"))
        Payout.objects.create(expense=first, paid_on=date(2026, 1, 5), amount=Decimal("5"), account="public")
        before = count()
        for month in range(2, 13):
            for category in ("rent", "goods", "meal"):
                e = Expense.objects.create(category=category, year=2026, month=month, description="x",
                                           amount=Decimal("10"), settlement="cash" if category == "goods" else "")
                Payout.objects.create(expense=e, paid_on=date(2026, month, 5), amount=Decimal("5"), account="public")
        self.assertEqual(count(), before)

    def test_payables_block(self):
        cash = Expense.objects.create(category="goods", settlement="cash", year=2026, month=3, description="a",
                                      amount=Decimal("100"))
        Expense.objects.create(category="goods", settlement="monthly", year=2026, month=3, description="b",
                               amount=Decimal("50"))
        Expense.objects.create(category="rent", year=2025, month=12, description="c", amount=Decimal("70"))
        Payout.objects.create(expense=cash, paid_on=date(2026, 3, 9), amount=Decimal("40"), account="public")
        block = self._get()["payables"]
        self.assertEqual([r["key"] for r in block["rows"]], [
            "goods_cash", "goods_monthly", "payroll", "social", "rent", "meal", "sample", "defect", "other"])
        rows = {r["key"]: r for r in block["rows"]}
        self.assertEqual((rows["goods_cash"]["unpaid"], rows["goods_monthly"]["unpaid"], rows["rent"]["amount"]),
                         ("60.00", "50.00", "0.00"))
        self.assertEqual((rows["goods_cash"]["amount"], rows["goods_cash"]["paid"]), ("100.00", "40.00"))
        self.assertEqual((block["carried_unpaid"], block["unpaid_total"]), ("70.00", "180.00"))
        self.assertEqual(block["loan_outstanding"], "0.00")

    def test_loan_outstanding_counts_into_unpaid_total_and_balances_block(self):
        settings = AccountingSettings.load()
        settings.opening_loan, settings.public_opening = Decimal("1000"), Decimal("80")
        settings.public_start = date(2025, 1, 1)
        settings.save()
        Expense.objects.create(category="rent", year=2026, month=3, description="c", amount=Decimal("70"))
        data = self._get()
        self.assertEqual(data["payables"]["loan_outstanding"], "1000.00")
        self.assertEqual(data["payables"]["unpaid_total"], "1070.00")
        self.assertEqual(data["balances"]["public"], "80.00")
        self.assertEqual((data["balances"]["private"], data["balances"]["total"]), (None, "80.00"))
        past = self._get(2025)["balances"]
        self.assertEqual(past["as_of"], "2025-12-31")

    def test_carried_unpaid_includes_prior_wages_and_ignores_paid_on(self):
        employee = Employee.objects.create(name="w", group="production")
        MonthlyPay.objects.create(employee=employee, year=2025, month=11, amount=Decimal("500"), group="production")
        MonthlyPay.objects.create(employee=employee, year=2026, month=1, amount=Decimal("300"), group="production")
        old = Expense.objects.create(category="goods", settlement="cash", year=2024, month=5, description="o",
                                     amount=Decimal("90"))
        Payout.objects.create(expense=old, paid_on=date(2026, 2, 1), amount=Decimal("20"), account="public")
        Payout.objects.create(wage_year=2025, wage_month=11, paid_on=date(2026, 1, 5), amount=Decimal("200"),
                              account="public")
        Payout.objects.create(wage_year=2026, wage_month=1, paid_on=date(2026, 2, 5), amount=Decimal("100"),
                              account="public")
        block = self._get()["payables"]
        rows = {r["key"]: r for r in block["rows"]}
        self.assertEqual((rows["payroll"]["amount"], rows["payroll"]["paid"], rows["payroll"]["unpaid"]),
                         ("300.00", "100.00", "200.00"))
        self.assertEqual(block["carried_unpaid"], "370.00")  # 90-20 + 500-200
        self.assertEqual(block["unpaid_total"], "570.00")

    def test_customer_block_matches_ledger(self):
        order = self.makeOrder("K-1", start_date=date(2026, 5, 1))
        OrderLedger.objects.create(order=order, amount_override=Decimal("300"))
        Payment.objects.create(order=order, amount=Decimal("100"), paid_on=date(2026, 5, 2))
        self.assertEqual(self._get()["customer"],
                         {"order_amount": "300.00", "received": "100.00", "outstanding": "200.00"})

    def test_monthly_sales_add_up_to_ledger_order_amount(self):
        from apps.proformas.models import ProformaInvoice, ProformaInvoiceItem

        self._sales(2026, 2, "300.10")
        self._sales(2026, 5, "700")
        draft = self.makeOrder("K-PI", start_date=date(2026, 5, 9))                 # 只有草稿 PI
        pi = ProformaInvoice.objects.create(order=draft, customer=self.customer, status="draft")
        ProformaInvoiceItem.objects.create(proforma=pi, quantity=Decimal("3"), unit_price=Decimal("12.5"))
        self._sales(2025, 12, "999")                                                # 别的年份不算
        data = self._get()
        sales = sum((Decimal(m["sales"]) for m in data["months"]), Decimal("0"))
        self.assertEqual(sales, Decimal(data["customer"]["order_amount"]))
        self.assertEqual(sales, Decimal("1037.60"))

    def test_payable_keys_cover_every_category(self):
        from .summary import PAYABLE_KEYS

        self.assertEqual(set(Expense.Category.values) | {"payroll"}, set(PAYABLE_KEYS))

    def test_payables_query_count_fixed(self):
        def count():
            with CaptureQueriesContext(connection) as ctx:
                self._get()
            return len(ctx)

        AccountingSettings.load()  # 设置行第一次读取时才建，先建好免得多算几条查询
        before = count()
        for year in (2024, 2025, 2026):
            for month in range(1, 13):
                e = Expense.objects.create(category="goods", settlement="monthly", year=year, month=month,
                                           description="x", amount=Decimal("10"))
                Payout.objects.create(expense=e, paid_on=date(year, month, 5), amount=Decimal("5"), account="public")
                Payout.objects.create(wage_year=year, wage_month=month, paid_on=date(year, month, 6),
                                      amount=Decimal("1"), account="public")
        self.assertEqual(count(), before)

    def test_admin_only_and_bad_year(self):
        self.assertEqual(self.client.get(URL, {"year": "x"}).status_code, 400)
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.get(URL, {"year": 2026}).status_code, 403)
