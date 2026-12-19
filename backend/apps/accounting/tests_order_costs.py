from datetime import date
from decimal import Decimal

from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.boms.models import Bom, BomItem

from .ledger import ledgerOrders
from .models import MonthlySales, OrderLedger, Payment
from .order_costs import orderCost, yearSalesByMonth
from .tests_base import AccountingTestCase

BASE = "/api/accounting/"


class OrderCostTests(AccountingTestCase):
    def _bom(self, order, status="confirmed", plan=120, amounts=("1.5", "2.25"), missing=False):
        bom = Bom.objects.create(order=order, status=status, plan_quantity=plan)
        for i, a in enumerate(amounts, 1):
            BomItem.objects.create(bom=bom, line_no=i, part_name=f"p{i}", quantity=1, unit_price=Decimal(a),
                                   amount=Decimal(a), price_missing=missing)
        return bom

    def test_cost_sources_in_order(self):
        order = self.makeOrder("C-1", quantity=100)
        self.assertEqual(orderCost(order)[:2], (None, ""))
        self._bom(order, status="draft", plan=None, missing=True)         # 计划数量空 → 用订单数量 100
        cost, source, bom = orderCost(order)
        self.assertEqual((cost, source), (Decimal("375.00"), "bom_draft"))
        self.assertEqual((bom["unit"], bom["quantity"], bom["draft"], bom["price_missing"]), (Decimal("3.75"), 100, True, True))
        self._bom(order, status="confirmed", plan=120)
        order = ledgerOrders().get(pk=order.pk)
        self.assertEqual(orderCost(order)[:2], (Decimal("450.00"), "bom"))  # 已确认优先于更早的草稿
        OrderLedger.objects.create(order=order, cost_override=Decimal("500"))
        order = ledgerOrders().get(pk=order.pk)
        self.assertEqual(orderCost(order)[:2], (Decimal("500.00"), "manual"))

    def test_bom_without_any_quantity_is_missing(self):
        order = self.makeOrder("C-2", quantity=None)
        self._bom(order, plan=None, missing=True)
        self.assertEqual(orderCost(order)[:2], (None, ""))

    def test_unusable_confirmed_bom_falls_back_to_draft(self):
        order = self.makeOrder("C-4", quantity=10)
        self._bom(order, status="draft", plan=None, amounts=("2",))
        Bom.objects.create(order=order, status="confirmed", plan_quantity=10)          # 已确认但没有明细，不可用
        order = ledgerOrders().get(pk=order.pk)
        cost, source, bom = orderCost(order)
        self.assertEqual((cost, source, bom["draft"]), (Decimal("20.00"), "bom_draft", True))

    def test_bom_cost_rounds_half_up(self):
        order = self.makeOrder("C-5", quantity=1)
        self._bom(order, plan=1, amounts=("0.125",))
        self.assertEqual(orderCost(order)[0], Decimal("0.13"))                       # 银行家舍入会得 0.12

    def test_month_sales_flags_bom_without_quantity(self):
        order = self.makeOrder("C-6", quantity=None, start_date=date(2026, 7, 3))
        OrderLedger.objects.create(order=order, amount_override=Decimal("80"))
        self._bom(order, plan=None)
        self.makeOrder("C-7", start_date=date(2026, 7, 4))                          # 没有 BOM
        data = self.client.get(f"{BASE}sales/2026/7/").data["data"]
        self.assertEqual(data["totals"]["missing_count"], 2)
        rows = {o["order_no"]: o for o in data["orders"]}
        self.assertEqual((rows["C-6"]["cost"], rows["C-6"]["bom"], rows["C-6"]["has_bom"]), (None, None, True))
        self.assertFalse(rows["C-7"]["has_bom"])

    def test_manual_zero_is_a_real_value(self):
        order = self.makeOrder("C-3")
        OrderLedger.objects.create(order=order, cost_override=Decimal("0"))
        order = ledgerOrders().get(pk=order.pk)
        self.assertEqual(orderCost(order)[:2], (Decimal("0"), "manual"))

    def test_month_sales(self):
        a = self.makeOrder("M-1", start_date=date(2026, 3, 2))
        b = self.makeOrder("M-2", start_date=date(2026, 3, 20))
        self.makeOrder("M-3", start_date=date(2026, 4, 1))
        OrderLedger.objects.create(order=a, amount_override=Decimal("1000"), cost_override=Decimal("400"))
        OrderLedger.objects.create(order=b, amount_override=Decimal("300"))
        Payment.objects.create(order=a, amount=Decimal("60"), paid_on=date(2026, 3, 31))
        MonthlySales.objects.create(year=2026, month=3, sales_amount=Decimal("5000"), sales_cost=Decimal("1"))  # 旧手填值不再用
        data = self.client.get(f"{BASE}sales/2026/3/").data["data"]
        self.assertEqual([o["order_no"] for o in data["orders"]], ["M-1", "M-2"])
        self.assertEqual(data["totals"], {"sales": "1300.00", "cost": "400.00", "profit": "900.00", "margin": "0.6923",
                                          "missing_count": 1, "missing_sales": "300.00",
                                          "held_count": 0, "held_cost": "0.00"})
        self.assertEqual(data["received"], "60.00")
        self.assertEqual((data["orders"][0]["profit"], data["orders"][1]["profit"]), ("600.00", None))
        self.assertIsNone(data["orders"][1]["bom"])

    def _heldOrders(self):
        a = self.makeOrder("H-1", start_date=date(2026, 5, 2))
        b = self.makeOrder("H-2", start_date=date(2026, 5, 3))
        c = self.makeOrder("H-3", start_date=date(2026, 5, 4))
        OrderLedger.objects.create(order=a, amount_override=Decimal("1000"), cost_override=Decimal("400"))
        OrderLedger.objects.create(order=b, cost_override=Decimal("250"))                   # 有成本，还没有金额
        OrderLedger.objects.create(order=c, amount_override=Decimal("0"), cost_override=Decimal("30"))  # 金额填 0 是有效值
        return b

    def test_cost_of_order_without_amount_is_held_out_of_month_totals(self):
        self._heldOrders()
        data = self.client.get(f"{BASE}sales/2026/5/").data["data"]
        self.assertEqual(data["totals"], {"sales": "1000.00", "cost": "430.00", "profit": "570.00", "margin": "0.5700",
                                          "missing_count": 0, "missing_sales": "0.00",
                                          "held_count": 1, "held_cost": "250.00"})
        held = next(o for o in data["orders"] if o["order_no"] == "H-2")
        self.assertEqual((held["amount"], held["cost"], held["profit"]), (None, "250.00", None))   # 行里仍显示成本

    def test_held_cost_counts_once_the_amount_is_filled(self):
        held = self._heldOrders()
        OrderLedger.objects.filter(order=held).update(amount_override=Decimal("600"))
        totals = self.client.get(f"{BASE}sales/2026/5/").data["data"]["totals"]
        self.assertEqual((totals["sales"], totals["cost"], totals["held_count"], totals["held_cost"]),
                         ("1600.00", "680.00", 0, "0.00"))

    def test_year_figures_hold_cost_of_order_without_amount(self):
        self._heldOrders()
        self.assertEqual(yearSalesByMonth(2026)[4], {"sales": Decimal("1000"), "cost": Decimal("430"), "has_sales": True})
        may = self.client.get(f"{BASE}summary/?year=2026").data["data"]["months"][4]
        self.assertEqual((may["sales"], may["sales_cost"], may["profit"]), ("1000.00", "430.00", "570.00"))

    def test_month_sales_bom_shape_and_query_count(self):
        def build(n):
            for i in range(n):
                order = self.makeOrder(f"Q-{n}-{i}", start_date=date(2026, 6, 1))
                OrderLedger.objects.create(order=order, amount_override=Decimal("100"))
                self._bom(order)

        def count():
            with CaptureQueriesContext(connection) as ctx:
                data = self.client.get(f"{BASE}sales/2026/6/").data["data"]
            return len(ctx), data

        build(2)
        few, data = count()
        self.assertEqual(data["orders"][0]["bom"], {"cost": "450.00", "unit": "3.75000", "quantity": 120,
                                                    "draft": False, "price_missing": False})
        build(5)
        many, data = count()
        self.assertEqual(len(data["orders"]), 7)
        self.assertEqual(few, many)

    def test_year_sales_by_month(self):
        order = self.makeOrder("Y-1", start_date=date(2026, 3, 2))
        OrderLedger.objects.create(order=order, amount_override=Decimal("100"), cost_override=Decimal("40"))
        months = yearSalesByMonth(2026)
        self.assertEqual(len(months), 12)
        self.assertEqual(months[2], {"sales": Decimal("100"), "cost": Decimal("40"), "has_sales": True})
        self.assertFalse(months[3]["has_sales"])

    def test_patch_cost_override_and_clear(self):
        order = self.makeOrder("P-1")
        url = f"{BASE}ledger/{order.id}/"
        self.assertEqual(self.client.patch(url, {"cost_override": "12.5"}, format="json").status_code, 200)
        self.assertEqual(OrderLedger.objects.get(order=order).cost_override, Decimal("12.50"))
        self.client.patch(url, {"cost_override": None}, format="json")
        self.assertIsNone(OrderLedger.objects.get(order=order).cost_override)
