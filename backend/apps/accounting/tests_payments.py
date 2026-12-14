from datetime import date

from apps.audit.models import AuditLog
from apps.orders.models import Order, OrderStageTransition

from .models import Payment, ShipmentRecord
from .tests_base import AccountingTestCase

BASE = "/api/accounting/"


class PaymentTests(AccountingTestCase):
    def setUp(self):
        super().setUp()
        self.order = self.makeOrder("PAY-1", quantity=100)

    def _row(self):
        res = self.client.get(BASE + "ledger/", {"year_from": 2026, "year_to": 2026})
        return res.data["data"]["groups"][0]["rows"][0]

    def _pay(self, amount="10.00"):
        return self.client.post(
            f"{BASE}ledger/{self.order.id}/payments/", {"paid_on": "2026-04-01", "amount": amount}, format="json"
        )

    def test_payment_crud_updates_ledger_and_audits(self):
        res = self._pay()
        self.assertEqual(res.status_code, 201, res.data)
        pid = res.data["data"]["id"]
        self.assertEqual(self._row()["paid"], "10.00")
        listed = self.client.get(f"{BASE}ledger/{self.order.id}/payments/")
        self.assertEqual([p["amount"] for p in listed.data["data"]["items"]], ["10.00"])
        self.client.patch(f"{BASE}payments/{pid}/", {"amount": "25"}, format="json")
        self.assertEqual(self._row()["paid"], "25.00")
        self.assertEqual(self.client.delete(f"{BASE}payments/{pid}/").status_code, 200)
        self.assertEqual(self._row()["paid"], "0.00")
        actions = list(
            AuditLog.objects.filter(target_type="accounting_payment").order_by("id").values_list("action", flat=True)
        )
        self.assertEqual(actions, ["create", "update", "delete"])

    def test_payment_rejects_zero_and_negative(self):
        for amount in ("0", "-5"):
            self.assertEqual(self._pay(amount).status_code, 400)
        self.assertEqual(Payment.objects.count(), 0)

    def test_shipment_rejects_zero(self):
        res = self.client.post(
            f"{BASE}ledger/{self.order.id}/shipments/", {"shipped_on": "2026-05-01", "quantity": 0}, format="json"
        )
        self.assertEqual(res.status_code, 400)

    def test_over_shipment_allowed(self):
        res = self.client.post(
            f"{BASE}ledger/{self.order.id}/shipments/", {"shipped_on": "2026-05-01", "quantity": 120}, format="json"
        )
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(self._row()["unshipped_qty"], -20)
        sid = res.data["data"]["id"]
        self.client.patch(f"{BASE}shipments/{sid}/", {"quantity": 40}, format="json")
        self.assertEqual(self._row()["shipped_qty"], 40)
        self.client.delete(f"{BASE}shipments/{sid}/")
        self.assertEqual(ShipmentRecord.objects.count(), 0)

    def test_stage_date_only_without_batches(self):
        OrderStageTransition.objects.create(
            order=self.order, from_stage="production", to_stage="shipping", actor=self.admin
        )
        self.assertIsNotNone(self._row()["stage_shipped_on"])
        ShipmentRecord.objects.create(order=self.order, shipped_on=date(2026, 5, 1), quantity=1)
        self.assertIsNone(self._row()["stage_shipped_on"])

    def test_delete_order_with_payment_returns_409(self):
        self._pay()
        res = self.client.delete(f"/api/orders/{self.order.id}/")
        self.assertEqual(res.status_code, 409, res.data)
        self.assertEqual(res.data["code"], "ACCOUNTING_ORDER_HAS_PAYMENTS")
        self.assertTrue(Order.objects.filter(pk=self.order.id).exists())
        self.assertFalse(AuditLog.objects.filter(target_type="order", action="delete").exists())

    def test_delete_order_without_payment_ok(self):
        self.assertEqual(self.client.delete(f"/api/orders/{self.order.id}/").status_code, 200)

    def test_non_admin_forbidden(self):
        self.client.force_authenticate(self.staff)
        self.assertEqual(self._pay().status_code, 403)
        self.assertEqual(self.client.get(f"{BASE}ledger/{self.order.id}/payments/").status_code, 403)
