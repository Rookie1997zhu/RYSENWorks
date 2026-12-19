from decimal import Decimal

from apps.proformas.models import ProformaInvoice, ProformaInvoiceItem

from .amounts import orderAmount
from .models import OrderLedger
from .tests_base import AccountingTestCase


class OrderAmountTests(AccountingTestCase):
    def setUp(self):
        super().setUp()
        self.order = self.makeOrder("AMT-1")

    def _pi(self, status, price=None, qty=10, **kw):
        pi = ProformaInvoice.objects.create(order=self.order, customer=self.customer, status=status, **kw)
        if price is not None:
            ProformaInvoiceItem.objects.create(proforma=pi, quantity=Decimal(qty), unit_price=Decimal(price))
        return pi

    def test_latest_confirmed_pi_wins(self):
        self._pi("confirmed", "5.00")
        self._pi("draft", "9.00")
        self.assertEqual(orderAmount(self.order), (Decimal("50.00"), "pi"))

    def test_draft_used_when_no_confirmed(self):
        self._pi("draft", "9.00")
        self.assertEqual(orderAmount(self.order), (Decimal("90.00"), "pi_draft"))

    def test_pi_without_items_ignored(self):
        self._pi("confirmed")
        self.assertEqual(orderAmount(self.order), (None, ""))

    def test_zero_total_pi_ignored(self):
        """订单表预填出的草稿 PI 有行但单价为 0，不能当作金额 0（已收清）。"""
        self._pi("draft", "0")
        self.assertEqual(orderAmount(self.order), (None, ""))

    def test_zero_total_confirmed_falls_back_to_priced_draft(self):
        self._pi("draft", "9.00")
        self._pi("confirmed", "0")
        self.assertEqual(orderAmount(self.order), (Decimal("90.00"), "pi_draft"))

    def test_override_beats_pi(self):
        self._pi("confirmed", "5.00")
        OrderLedger.objects.create(order=self.order, amount_override=Decimal("0"))
        self.order.refresh_from_db()
        self.assertEqual(orderAmount(self.order), (Decimal("0"), "manual"))

    def test_freight_not_included(self):
        self._pi("confirmed", "5.00", freight_amount=Decimal("100"))
        self.assertEqual(orderAmount(self.order)[0], Decimal("50.00"))
