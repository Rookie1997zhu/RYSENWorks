from datetime import date
from decimal import Decimal

from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.audit.models import AuditLog
from apps.orders.models import Order

from .models import OrderLedger
from .tests_base import AccountingTestCase

URL = "/api/accounting/ledger/"


class LedgerTests(AccountingTestCase):
    def _order(self, no, amount=None, paid=None, paid_on=date(2026, 4, 1), **kw):
        order = self.makeOrder(no, **kw)
        if amount is not None or paid is not None:
            OrderLedger.objects.create(
                order=order,
                amount_override=None if amount is None else Decimal(amount),
                paid_amount=None if paid is None else Decimal(paid),
                paid_on=None if paid is None else paid_on,
            )
        return order

    def _ledger(self, year_from=2026, year_to=2026):
        res = self.client.get(URL, {"year_from": year_from, "year_to": year_to})
        self.assertEqual(res.status_code, 200, res.data)
        return res.data["data"]

    def _rows(self, data):
        return {row["order_no"]: row for group in data["groups"] for row in group["rows"]}

    def test_balance_outstanding_and_overpaid(self):
        self._order("A", "100", "40")
        self._order("B", "100", "130")
        self._order("C", "100")
        data = self._ledger()
        self.assertEqual(data["totals"]["outstanding"], "160.00")
        self.assertEqual(data["totals"]["overpaid"], "30.00")
        self.assertEqual(data["totals"]["received"], "170.00")
        self.assertEqual(data["totals"]["order_amount"], "300.00")
        self.assertEqual(self._rows(data)["B"]["balance"], "-30.00")
        self.assertEqual(data["groups"][0]["subtotal"]["paid"], "170.00")

    def test_settled_excluded_from_outstanding(self):
        order = self._order("A", "100")
        res = self.client.post(URL + "settle/", {"order_ids": [order.id], "settled": True}, format="json")
        self.assertEqual(res.data["data"]["updated"], 1, res.data)
        data = self._ledger()
        row = self._rows(data)["A"]
        self.assertIsNone(row["balance"])
        self.assertTrue(row["settled"])
        self.assertEqual(row["pay_status"], "paid")
        self.assertEqual(data["totals"]["order_amount"], "100.00")
        self.assertEqual(data["totals"]["outstanding"], "0.00")
        self.assertTrue(AuditLog.objects.filter(target_type="accounting_ledger", order=order).exists())
        self.client.post(URL + "settle/", {"order_ids": [order.id], "settled": False}, format="json")
        self.assertEqual(self._ledger()["totals"]["outstanding"], "100.00")

    def test_amount_missing_with_payment(self):
        self._order("A", paid="50")
        data = self._ledger()
        self.assertEqual(data["totals"]["received"], "50.00")
        self.assertEqual(data["totals"]["outstanding"], "0.00")
        self.assertEqual(data["totals"]["overpaid"], "0.00")
        self.assertIsNone(self._rows(data)["A"]["amount"])

    def test_year_uses_start_date_and_later_payment_counts(self):
        self._order("A", "100", "100", paid_on=date(2027, 1, 5))
        self._order("B", "100", start_date=date(2025, 12, 31))
        data = self._ledger()
        self.assertEqual(list(self._rows(data)), ["A"])
        self.assertEqual(self._rows(data)["A"]["paid"], "100.00")
        self.assertEqual(self._rows(data)["A"]["paid_on"], "2027-01-05")

    def test_pay_status(self):
        self._order("FULL", "100", "100")
        self._order("OVER", "100", "130")
        self._order("PART", "100", "99.99")
        self._order("NONE", "100")
        self._order("NOAMT", paid="50")
        rows = self._rows(self._ledger())
        self.assertEqual(
            {no: row["pay_status"] for no, row in rows.items()},
            {"FULL": "paid", "OVER": "paid", "PART": "unpaid", "NONE": "unpaid", "NOAMT": "unpaid"},
        )
        self.assertIsNone(rows["NONE"]["paid"])

    def test_shipping_fields_removed(self):
        self._order("A")
        row = self._rows(self._ledger())["A"]
        for key in ("quantity", "shipments", "shipped_qty", "unshipped_qty", "stage_shipped_on", "delivery_date"):
            self.assertNotIn(key, row)

    def test_patch_paid_amount_and_date(self):
        order = self._order("A", "100")
        url = f"{URL}{order.id}/"
        res = self.client.patch(url, {"paid_amount": "100", "paid_on": "2026-05-02"}, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        row = self._rows(self._ledger())["A"]
        self.assertEqual(
            (row["paid"], row["paid_on"], row["balance"], row["pay_status"]), ("100.00", "2026-05-02", "0.00", "paid")
        )
        self.client.patch(url, {"paid_amount": None, "paid_on": None}, format="json")
        row = self._rows(self._ledger())["A"]
        self.assertEqual((row["paid"], row["paid_on"], row["balance"]), (None, None, "100.00"))
        self.assertEqual(self.client.patch(url, {"paid_amount": "-1"}, format="json").status_code, 400)
        log = AuditLog.objects.filter(target_type="accounting_ledger", order=order).order_by("id").first()
        self.assertIn("paid_amount", log.changes)

    def test_sample_orders_excluded(self):
        self._order("S", order_type=Order.OrderType.SAMPLE)
        self.assertEqual(self._ledger()["groups"], [])

    def test_override_and_note_patch(self):
        order = self._order("A")
        res = self.client.patch(f"{URL}{order.id}/", {"amount_override": "12.5", "note": "n"}, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        row = self._rows(self._ledger())["A"]
        self.assertEqual((row["amount"], row["amount_source"], row["note"]), ("12.50", "manual", "n"))
        self.client.patch(f"{URL}{order.id}/", {"amount_override": None}, format="json")
        row = self._rows(self._ledger())["A"]
        self.assertEqual((row["amount"], row["note"]), (None, "n"))

    def test_non_admin_forbidden(self):
        order = self._order("A")
        for user in (self.staff, self.buyer):
            self.client.force_authenticate(user)
            self.assertEqual(self.client.get(URL, {"year_from": 2026, "year_to": 2026}).status_code, 403)
            self.assertEqual(self.client.patch(f"{URL}{order.id}/", {}, format="json").status_code, 403)
            self.assertEqual(self.client.post(URL + "settle/", {}, format="json").status_code, 403)

    def test_query_count_stable(self):
        def count():
            with CaptureQueriesContext(connection) as ctx:
                self._ledger()
            return len(ctx)

        self._order("A", "1", "1")
        self._order("B", "1", "1")
        first = count()
        for no in "CDEF":
            self._order(no, "1", "1")
        self.assertEqual(count(), first)
