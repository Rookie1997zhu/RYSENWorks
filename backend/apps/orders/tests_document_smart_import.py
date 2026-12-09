"""Tests for Ordersheet / PI / shipment smart import."""
from __future__ import annotations

from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from openpyxl import Workbook
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.logistics.models import Shipment
from apps.orders.document_smart_extract import DocumentSmartError
from apps.orders.document_smart_service import (
    confirmDocumentSmartImport,
    createDocumentSmartImport,
    run_document_smart_import,
)
from apps.orders.models import DocumentSmartImport, Order
from apps.ordersheets.models import Ordersheet, OrdersheetItem, OrdersheetItemImage
from apps.proformas.models import ProformaInvoice, ProformaInvoiceItem

User = get_user_model()

def _tinyPng() -> bytes:
    from io import BytesIO

    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (8, 8), color=(20, 140, 220)).save(buf, format="PNG")
    return buf.getvalue()


def _ordersheetBytes() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws["A1"] = "ORDER SHEET"
    ws["C1"] = "Customer"
    ws["D4"] = "Specification"
    ws["H1"] = "EXPORT"
    ws["A2"] = "HELLO"
    ws["C2"] = "END"
    ws["D2"] = "RY-DOC-SMART-001"
    ws["F2"] = "2026-04-01"
    ws["G2"] = "2026-05-01"
    ws["B5"] = "Description"
    ws["C5"] = "Picture"
    ws["A6"] = 1
    ws["B6"] = "LED PART"
    ws["D6"] = "M-1"
    ws["F6"] = 10
    ws["G6"] = 2
    ws["I6"] = "9405.42"
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _proformaBytes() -> bytes:
    # Fall back to hetero path via mocked extract; keep a minimal workbook for upload.
    wb = Workbook()
    ws = wb.active
    ws["A1"] = "PI"
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


@override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
)
class DocumentSmartImportTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="doc_admin", password="x", role="admin")
        self.customer = Customer.objects.create(name="HM", name_en="HELLO")
        self.order = Order.objects.create(
            order_no="RY-DOC-SMART-001",
            customer=self.customer,
            delivery_date="2026-05-01",
            start_date="2026-04-01",
            created_by=self.admin,
        )
        self.client.force_authenticate(self.admin)

    @patch("apps.orders.document_smart_service.enqueue_document_smart_import")
    def test_ordersheet_confirm_pairs_pi(self, _enqueue):
        uploaded = SimpleUploadedFile("os.xlsx", _ordersheetBytes(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        job = createDocumentSmartImport(
            order=self.order, uploaded=uploaded, actor=self.admin, target_kind="ordersheet"
        )
        result = run_document_smart_import(job.id)
        self.assertTrue(result["ok"], result)
        job.refresh_from_db()
        self.assertEqual(job.status, DocumentSmartImport.Status.READY)
        confirmed = confirmDocumentSmartImport(job=job, actor=self.admin)
        self.assertEqual(confirmed.pair_status, DocumentSmartImport.PairStatus.CREATED)
        self.assertEqual(Ordersheet.objects.filter(order=self.order).count(), 1)
        self.assertEqual(ProformaInvoice.objects.filter(order=self.order).count(), 1)
        sheet = confirmed.result_ordersheet
        self.assertEqual(sheet.items.first().description, "LED PART")
        pi = confirmed.pair_proforma
        self.assertEqual(pi.items.first().quantity, Decimal("12"))

    @patch("apps.orders.document_smart_service.enqueue_document_smart_import")
    def test_ordersheet_requires_overwrite_for_draft_pi(self, _enqueue):
        pi = ProformaInvoice.objects.create(order=self.order, created_by=self.admin, status="draft")
        ProformaInvoiceItem.objects.create(
            proforma=pi, line_no=1, model_name="OLD", quantity=Decimal("1")
        )
        uploaded = SimpleUploadedFile(
            "os.xlsx",
            _ordersheetBytes(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        job = createDocumentSmartImport(
            order=self.order, uploaded=uploaded, actor=self.admin, target_kind="ordersheet"
        )
        run_document_smart_import(job.id)
        with self.assertRaises(DocumentSmartError) as raised:
            confirmDocumentSmartImport(job=job, actor=self.admin, overwrite=False)
        self.assertEqual(raised.exception.code, "DOC_SMART_OVERWRITE_REQUIRED")
        self.assertEqual(raised.exception.errors.get("pair", {}).get("id"), pi.id)
        self.assertEqual(ProformaInvoice.objects.filter(order=self.order).count(), 1)
        self.assertEqual(Ordersheet.objects.filter(order=self.order).count(), 0)

    @patch("apps.orders.document_smart_service.enqueue_ordersheet_document_generation")
    @patch("apps.orders.document_smart_service.enqueue_proforma_document_generation")
    @patch("apps.orders.document_smart_service.enqueue_document_smart_import")
    def test_ordersheet_overwrites_draft_pi(self, _enqueue, _enqueue_pi, _enqueue_os):
        pi = ProformaInvoice.objects.create(order=self.order, created_by=self.admin, status="draft")
        ProformaInvoiceItem.objects.create(
            proforma=pi, line_no=1, model_name="OLD", quantity=Decimal("1")
        )
        uploaded = SimpleUploadedFile(
            "os.xlsx",
            _ordersheetBytes(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        job = createDocumentSmartImport(
            order=self.order, uploaded=uploaded, actor=self.admin, target_kind="ordersheet"
        )
        run_document_smart_import(job.id)
        confirmed = confirmDocumentSmartImport(job=job, actor=self.admin, overwrite=True)
        self.assertEqual(confirmed.pair_status, DocumentSmartImport.PairStatus.OVERWRITTEN)
        self.assertEqual(ProformaInvoice.objects.filter(order=self.order).count(), 1)
        self.assertEqual(Ordersheet.objects.filter(order=self.order).count(), 1)
        self.assertEqual(confirmed.pair_proforma_id, pi.id)
        pi.refresh_from_db()
        self.assertEqual(pi.items.count(), 1)
        self.assertEqual(pi.items.first().quantity, Decimal("12"))

    @patch("apps.orders.document_smart_service.enqueue_document_smart_import")
    def test_ordersheet_skips_confirmed_pi(self, _enqueue):
        ProformaInvoice.objects.create(
            order=self.order, created_by=self.admin, status=ProformaInvoice.Status.CONFIRMED
        )
        uploaded = SimpleUploadedFile(
            "os.xlsx",
            _ordersheetBytes(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        job = createDocumentSmartImport(
            order=self.order, uploaded=uploaded, actor=self.admin, target_kind="ordersheet"
        )
        run_document_smart_import(job.id)
        confirmed = confirmDocumentSmartImport(job=job, actor=self.admin)
        self.assertEqual(confirmed.pair_status, DocumentSmartImport.PairStatus.SKIPPED_EXISTS)
        self.assertEqual(ProformaInvoice.objects.filter(order=self.order).count(), 1)
        again = confirmDocumentSmartImport(job=confirmed, actor=self.admin)
        self.assertEqual(again.result_ordersheet_id, confirmed.result_ordersheet_id)

    @patch("apps.orders.document_smart_service.enqueue_ordersheet_document_generation")
    @patch("apps.orders.document_smart_service.enqueue_proforma_document_generation")
    @patch("apps.orders.document_smart_service.enqueue_document_smart_import")
    def test_ordersheet_overwrites_draft_ordersheet(self, _enqueue, _enqueue_pi, _enqueue_os):
        sheet = Ordersheet.objects.create(order=self.order, created_by=self.admin, status="draft")
        OrdersheetItem.objects.create(
            ordersheet=sheet, line_no=1, description="OLD", quantity=Decimal("1")
        )
        uploaded = SimpleUploadedFile(
            "os.xlsx",
            _ordersheetBytes(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        job = createDocumentSmartImport(
            order=self.order, uploaded=uploaded, actor=self.admin, target_kind="ordersheet"
        )
        run_document_smart_import(job.id)
        with self.assertRaises(DocumentSmartError) as raised:
            confirmDocumentSmartImport(job=job, actor=self.admin, overwrite=False)
        self.assertEqual(raised.exception.code, "DOC_SMART_OVERWRITE_REQUIRED")
        confirmed = confirmDocumentSmartImport(job=job, actor=self.admin, overwrite=True)
        self.assertEqual(Ordersheet.objects.filter(order=self.order).count(), 1)
        self.assertEqual(confirmed.result_ordersheet_id, sheet.id)
        sheet.refresh_from_db()
        self.assertEqual(sheet.items.first().description, "LED PART")
        self.assertEqual(confirmed.pair_status, DocumentSmartImport.PairStatus.CREATED)

    @patch("apps.orders.document_smart_service.enqueue_ordersheet_document_generation")
    @patch("apps.orders.document_smart_service.enqueue_proforma_document_generation")
    @patch("apps.orders.document_smart_service.enqueue_document_smart_import")
    @patch("apps.orders.document_smart_service.extractDocumentPreview")
    def test_proforma_overwrites_draft_ordersheet(self, extract, _enqueue, _enqueue_pi, _enqueue_os):
        sheet = Ordersheet.objects.create(order=self.order, created_by=self.admin, status="draft")
        OrdersheetItem.objects.create(
            ordersheet=sheet, line_no=1, description="OLD", quantity=Decimal("9")
        )
        extract.return_value = (
            {
                "target_kind": "proforma",
                "header": {"pi_no": "PI-1", "issue_date": "2026-04-01", "customer_name": "HELLO"},
                "items": [
                    {
                        "line_no": 1,
                        "model_name": "BOX",
                        "quantity": "5",
                        "unit_price": "1.5",
                        "real_price": "1",
                        "remark": "",
                        "excluded": False,
                        "issues": [],
                    }
                ],
                "issues": [],
                "order_mismatch": False,
                "_images": {},
            },
            0,
            "hetero_xlsx",
        )
        uploaded = SimpleUploadedFile(
            "pi.xlsx",
            _proformaBytes(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        job = createDocumentSmartImport(
            order=self.order, uploaded=uploaded, actor=self.admin, target_kind="proforma"
        )
        run_document_smart_import(job.id)
        confirmed = confirmDocumentSmartImport(job=job, actor=self.admin, overwrite=True)
        self.assertEqual(confirmed.pair_status, DocumentSmartImport.PairStatus.OVERWRITTEN)
        self.assertEqual(Ordersheet.objects.filter(order=self.order).count(), 1)
        self.assertEqual(confirmed.pair_ordersheet_id, sheet.id)
        sheet.refresh_from_db()
        self.assertEqual(sheet.items.first().quantity, Decimal("5"))

    @patch("apps.orders.document_smart_service.enqueue_document_smart_import")
    @patch("apps.orders.document_smart_service.extractDocumentPreview")
    def test_proforma_pairs_ordersheet(self, extract, _enqueue):
        extract.return_value = (
            {
                "target_kind": "proforma",
                "header": {"pi_no": "PI-1", "issue_date": "2026-04-01", "customer_name": "HELLO"},
                "items": [
                    {
                        "line_no": 1,
                        "model_name": "BOX",
                        "quantity": "5",
                        "unit_price": "1.5",
                        "real_price": "1",
                        "remark": "",
                        "excluded": False,
                        "issues": [],
                    }
                ],
                "issues": [],
                "order_mismatch": False,
                "_images": {},
            },
            0,
            "hetero_xlsx",
        )
        uploaded = SimpleUploadedFile("pi.xlsx", _proformaBytes(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        job = createDocumentSmartImport(
            order=self.order, uploaded=uploaded, actor=self.admin, target_kind="proforma"
        )
        run_document_smart_import(job.id)
        confirmed = confirmDocumentSmartImport(job=job, actor=self.admin)
        self.assertEqual(confirmed.pair_status, DocumentSmartImport.PairStatus.CREATED)
        self.assertEqual(ProformaInvoice.objects.filter(order=self.order).count(), 1)
        self.assertEqual(Ordersheet.objects.filter(order=self.order).count(), 1)
        self.assertEqual(confirmed.pair_ordersheet.items.first().quantity, Decimal("5"))

    @patch("apps.orders.document_smart_service.enqueue_document_smart_import")
    @patch("apps.orders.document_smart_service.extractDocumentPreview")
    def test_shipment_independent(self, extract, _enqueue):
        extract.return_value = (
            {
                "target_kind": "shipment",
                "header": {"transport_mode": "air", "consignee_name": "HELLO"},
                "items": [
                    {
                        "line_no": 1,
                        "description": "LAMP",
                        "quantity": "3",
                        "excluded": False,
                        "issues": [],
                    }
                ],
                "issues": [],
                "order_mismatch": False,
                "_images": {},
            },
            0,
            "hetero_xlsx",
        )
        uploaded = SimpleUploadedFile("sh.xlsx", _proformaBytes(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        job = createDocumentSmartImport(
            order=self.order, uploaded=uploaded, actor=self.admin, target_kind="shipment"
        )
        run_document_smart_import(job.id)
        confirmed = confirmDocumentSmartImport(job=job, actor=self.admin)
        self.assertEqual(confirmed.pair_status, DocumentSmartImport.PairStatus.NOT_APPLICABLE)
        self.assertEqual(Shipment.objects.filter(order=self.order).count(), 1)
        self.assertEqual(Ordersheet.objects.filter(order=self.order).count(), 0)
        self.assertEqual(ProformaInvoice.objects.filter(order=self.order).count(), 0)

    @patch("apps.orders.document_smart_service.enqueue_document_smart_import", lambda *a, **k: None)
    def test_api_upload_requires_permission(self):
        purchase = User.objects.create_user(username="buyer", password="x", role="purchase")
        self.client.force_authenticate(purchase)
        uploaded = SimpleUploadedFile("os.xlsx", _ordersheetBytes(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        res = self.client.post(
            f"/api/orders/{self.order.id}/document-smart-imports/",
            {"target_kind": "shipment", "file": uploaded},
            format="multipart",
        )
        self.assertEqual(res.status_code, 403)

    @patch("apps.orders.document_smart_service.enqueue_document_smart_import")
    @patch("apps.orders.document_smart_service.extractDocumentPreview")
    def test_ordersheet_keeps_design_issue_and_extra_images(self, extract, _enqueue):
        extract.return_value = (
            {
                "target_kind": "ordersheet",
                "header": {
                    "customer_display": "HELLO",
                    "design_issue": "Check LED polarity",
                    "order_date": "2026-04-01",
                    "export_date": "2026-05-01",
                },
                "items": [
                    {
                        "line_no": 1,
                        "description": "LED PART",
                        "model_no": "M-1",
                        "quantity": "10",
                        "spare_quantity": "2",
                        "note_link": "",
                        "hs_code": "9405.42",
                        "excluded": False,
                        "issues": [],
                        "image_bytes": _tinyPng(),
                        "extra_image_bytes": [_tinyPng()],
                        "has_image": True,
                    }
                ],
                "issues": [],
                "order_mismatch": False,
            },
            0,
            "template_xlsx",
        )
        uploaded = SimpleUploadedFile(
            "os.xlsx",
            _ordersheetBytes(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        job = createDocumentSmartImport(
            order=self.order, uploaded=uploaded, actor=self.admin, target_kind="ordersheet"
        )
        run_document_smart_import(job.id)
        confirmed = confirmDocumentSmartImport(job=job, actor=self.admin)
        sheet = confirmed.result_ordersheet
        self.assertEqual(sheet.design_issue, "Check LED polarity")
        item = sheet.items.first()
        self.assertIsNotNone(item.image_id)
        self.assertEqual(OrdersheetItemImage.objects.filter(item=item).count(), 1)
