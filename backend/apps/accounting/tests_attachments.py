import json
from datetime import date
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APIClient

from apps.orders.models import Order

from .models import AccountingAttachment, Expense
from .tests_base import AccountingTestCase

BASE = "/api/accounting/"


@override_settings(STORAGES={"default": {"BACKEND": "django.core.files.storage.InMemoryStorage"}})
class AttachmentTests(AccountingTestCase):
    def setUp(self):
        super().setUp()
        self.expense = Expense.objects.create(
            category="rent", spent_on=date(2026, 3, 1), description="x", amount=Decimal("1")
        )

    def _upload(self, name="r.pdf", content=b"%PDF-1", owner_type="expense", owner_id=None):
        return self.client.post(
            f"{BASE}attachments/",
            {"owner_type": owner_type, "owner_id": owner_id or self.expense.id, "file": SimpleUploadedFile(name, content)},
            format="multipart",
        )

    def test_upload_download_delete(self):
        res = self._upload()
        self.assertEqual(res.status_code, 201, res.data)
        pk = res.data["data"]["id"]
        listed = self.client.get(f"{BASE}attachments/", {"owner_type": "expense", "owner_id": self.expense.id})
        body = json.dumps(listed.data["data"])
        self.assertIn("r.pdf", body)
        self.assertNotIn('"url"', body)
        self.assertNotIn("/media/", body)
        download = self.client.get(f"{BASE}attachments/{pk}/download/")
        self.assertEqual(download.status_code, 200)
        self.assertEqual(b"".join(download.streaming_content), b"%PDF-1")
        self.assertIn("attachment", download["Content-Disposition"])
        self.assertEqual(self.client.delete(f"{BASE}attachments/{pk}/").status_code, 200)
        self.assertEqual(AccountingAttachment.objects.count(), 0)

    def test_upload_rejects_exe_and_oversize(self):
        self.assertEqual(self._upload("a.exe").status_code, 400)
        self.assertEqual(self._upload("a.pdf", b"0" * (20 * 1024 * 1024 + 1)).status_code, 400)
        self.assertEqual(self._upload(owner_id=999999).status_code, 404)

    def test_download_requires_admin(self):
        pk = self._upload().data["data"]["id"]
        url = f"{BASE}attachments/{pk}/download/"
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(APIClient().get(url).status_code, 401)

    def test_deleting_owner_removes_attachments(self):
        self._upload()
        self.client.delete(f"{BASE}expenses/{self.expense.id}/")
        self.assertEqual(AccountingAttachment.objects.count(), 0)

    def test_order_vouchers(self):
        order = self.makeOrder("ATT-1")
        self.assertEqual(self._upload(owner_type="order", owner_id=order.id).status_code, 201)
        self.assertEqual(self._upload(owner_type="order", owner_id=order.id).status_code, 201)
        sample = self.makeOrder("ATT-S", order_type=Order.OrderType.SAMPLE)
        self.assertEqual(self._upload(owner_type="order", owner_id=sample.id).status_code, 404)
        ledger = self.client.get(f"{BASE}ledger/", {"year_from": 2026, "year_to": 2026}).data["data"]
        self.assertEqual(ledger["groups"][0]["rows"][0]["voucher_count"], 2)
