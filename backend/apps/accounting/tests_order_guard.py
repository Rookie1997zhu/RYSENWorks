from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from apps.audit.models import AuditLog
from apps.orders.models import Order

from .models import AccountingAttachment, OrderLedger
from .tests_base import AccountingTestCase


@override_settings(STORAGES={"default": {"BACKEND": "django.core.files.storage.InMemoryStorage"}})
class OrderDeleteGuardTests(AccountingTestCase):
    """有收款金额或汇款凭证的订单不能删。"""

    def setUp(self):
        super().setUp()
        self.order = self.makeOrder("DEL-1")

    def _delete(self):
        return self.client.delete(f"/api/orders/{self.order.id}/")

    def _assertBlocked(self):
        res = self._delete()
        self.assertEqual(res.status_code, 409, res.data)
        self.assertEqual(res.data["code"], "ACCOUNTING_ORDER_HAS_PAYMENTS")
        self.assertTrue(Order.objects.filter(pk=self.order.id).exists())
        self.assertFalse(AuditLog.objects.filter(target_type="order", action="delete").exists())

    def test_blocked_with_paid_amount(self):
        OrderLedger.objects.create(order=self.order, paid_amount=Decimal("1"))
        self._assertBlocked()

    def test_blocked_with_voucher_only(self):
        res = self.client.post(
            "/api/accounting/attachments/",
            {"owner_type": "order", "owner_id": self.order.id, "file": SimpleUploadedFile("v.pdf", b"%PDF-1")},
            format="multipart",
        )
        self.assertEqual(res.status_code, 201, res.data)
        self._assertBlocked()
        AccountingAttachment.objects.all().delete()
        self.assertEqual(self._delete().status_code, 200)

    def test_allowed_with_note_or_zero_paid(self):
        OrderLedger.objects.create(order=self.order, note="n", paid_amount=Decimal("0"))
        self.assertEqual(self._delete().status_code, 200)
