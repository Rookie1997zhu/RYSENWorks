from datetime import date, datetime
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.orders.models import Order, OrderStageTransition

from .models import AccountingAttachment, OrderLedger, Payment
from .tests_base import AccountingTestCase

LEDGER = "/api/accounting/ledger/"


@override_settings(STORAGES={"default": {"BACKEND": "django.core.files.storage.InMemoryStorage"}})
class PaymentTests(AccountingTestCase):
    def setUp(self):
        super().setUp()
        self.order = self.makeOrder("PAY-1")
        OrderLedger.objects.create(order=self.order, amount_override=Decimal("100"))
        self.url = f"{LEDGER}{self.order.id}/payments/"

    def add(self, amount="30", paid_on="2026-04-01", **kw):
        return self.client.post(self.url, {"amount": amount, "paid_on": paid_on, "account": "public", **kw}, format="json")

    def row(self):
        res = self.client.get(LEDGER, {"year_from": 2026, "year_to": 2026})
        return res.data["data"]["groups"][0]["rows"][0]

    def test_installments_add_up(self):
        self.assertEqual(self.add("30", "2026-05-09", note="二期").status_code, 201)
        self.add("20", "2026-04-01", note="定金")
        row = self.row()
        self.assertEqual(
            (row["paid"], row["paid_on"], row["payment_count"], row["balance"], row["pay_status"]),
            ("50.00", "2026-05-09", 2, "50.00", "partial"),
        )
        self.add("50", "2026-06-01")
        self.assertEqual(self.row()["pay_status"], "paid")
        items = self.client.get(self.url).data["data"]["items"]
        self.assertEqual([p["paid_on"] for p in items], ["2026-04-01", "2026-05-09", "2026-06-01"])
        self.assertEqual(AuditLog.objects.filter(target_type="accounting_payment", order=self.order).count(), 3)

    def test_edit_and_delete(self):
        pk = self.add().data["data"]["id"]
        url = f"/api/accounting/payments/{pk}/"
        self.assertEqual(self.client.patch(url, {"amount": "45"}, format="json").status_code, 200)
        self.assertEqual(self.row()["paid"], "45.00")
        self.client.post(
            "/api/accounting/attachments/",
            {"owner_type": "payment", "owner_id": pk, "file": SimpleUploadedFile("slip.pdf", b"%PDF-1")},
            format="multipart",
        )
        self.assertEqual(self.client.get(self.url).data["data"]["items"][0]["voucher_count"], 1)
        self.assertEqual(self.row()["voucher_count"], 0)
        self.assertEqual(self.client.delete(url).status_code, 200)
        self.assertFalse(AccountingAttachment.objects.exists())
        row = self.row()
        self.assertEqual((row["paid"], row["paid_on"], row["payment_count"], row["pay_status"]), (None, None, 0, "unpaid"))

    def test_validation_and_access(self):
        for bad in ({"amount": "0"}, {"amount": "-1"}, {"paid_on": None}, {"paid_on": ""}):
            self.assertEqual(self.add(**bad).status_code, 400, bad)
        sample = self.makeOrder("SAMPLE-1", order_type=Order.OrderType.SAMPLE)
        self.assertEqual(self.client.get(f"{LEDGER}{sample.id}/payments/").status_code, 404)
        pk = self.add().data["data"]["id"]
        for user in (self.staff, self.buyer):
            self.client.force_authenticate(user)
            self.assertEqual(self.client.get(self.url).status_code, 403)
            self.assertEqual(self.add().status_code, 403)
            self.assertEqual(self.client.delete(f"/api/accounting/payments/{pk}/").status_code, 403)

    def test_ledger_patch_no_longer_writes_payments(self):
        self.client.patch(f"{LEDGER}{self.order.id}/", {"paid_amount": "99"}, format="json")
        self.assertFalse(Payment.objects.exists())


class ShippingColumnTests(AccountingTestCase):
    def row(self):
        res = self.client.get(LEDGER, {"year_from": 2026, "year_to": 2026})
        row = res.data["data"]["groups"][0]["rows"][0]
        return row["shipped_qty"], row["shipped_on"], row["shipped_source"]

    def finish(self, order, day):
        item = OrderStageTransition.objects.create(
            order=order, from_stage="shipping", to_stage="done", kind="advance", actor=self.admin
        )
        when = timezone.make_aware(datetime(day.year, day.month, day.day, 23, 30))
        OrderStageTransition.objects.filter(pk=item.pk).update(created_at=when)

    def test_date_comes_from_the_latest_completion_while_done(self):
        order = self.makeOrder("SHIP-1", quantity=500)
        self.assertEqual(self.row(), (500, None, None))
        self.finish(order, date(2026, 5, 2))
        self.assertEqual(self.row(), (500, None, None))  # 阶段还不是完成（回档过）
        order.current_stage = Order.Stage.DONE
        order.save()
        self.finish(order, date(2026, 6, 8))
        self.assertEqual(self.row(), (500, "2026-06-08", "auto"))

    def test_manual_date_wins_and_can_be_cleared(self):
        order = self.makeOrder("SHIP-2", quantity=None, current_stage=Order.Stage.DONE)
        url = f"{LEDGER}{order.id}/"
        self.assertEqual(self.row(), (None, None, None))
        res = self.client.patch(url, {"shipped_on": "2026-01-15"}, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(self.row(), (None, "2026-01-15", "manual"))
        self.finish(order, date(2026, 6, 8))
        self.assertEqual(self.row()[1:], ("2026-01-15", "manual"))
        self.client.patch(url, {"shipped_on": None}, format="json")
        self.assertEqual(self.row()[1:], ("2026-06-08", "auto"))
