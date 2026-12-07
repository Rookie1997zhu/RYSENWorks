"""Tests for BOM smart import: standard gate, preview, confirm, isolation."""
from __future__ import annotations

from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from openpyxl import Workbook
from rest_framework.test import APIClient

from apps.boms.document_builder import renderBomWorkbook
from apps.boms.import_parser import detectBomWorkbookKind, parseBomWorkbook
from apps.boms.models import Bom, BomSmartImport
from apps.boms.serializers import deriveAmount
from apps.boms.smart_extract import extractBomSmartPreview
from apps.boms.smart_import_service import (
    confirmBomSmartImport,
    createBomSmartImport,
    publicPreview,
    run_bom_smart_import,
    updateBomSmartImportPreview,
)
from apps.catalog.models import Customer
from apps.orders.models import Order

User = get_user_model()


def _standardXlsxBytes(*, qty="2", price="0.015625", part="SCREW") -> bytes:
    wb = Workbook()
    ws = wb.active
    ws["A1"] = "TEST Part List"
    ws["I2"] = "V 1.0P"
    ws["J2"] = timezone.localdate().isoformat()
    ws["L2"] = "QA"
    ws.cell(3, 6, "Part")
    ws.cell(3, 7, "Parameter")
    ws.cell(3, 13, "Q'ty")
    ws.cell(3, 14, "Price")
    ws.cell(4, 2, "1")
    ws.cell(4, 6, part)
    ws.cell(4, 7, "1.7*6")
    ws.cell(4, 13, Decimal(qty))
    ws.cell(4, 14, Decimal(price))
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _heteroXlsxBytes() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws["A1"] = "Supplier BOM"
    ws.cell(2, 1, "Item")
    ws.cell(2, 2, "Name")
    ws.cell(2, 3, "Qty")
    ws.cell(2, 4, "Unit Price")
    ws.cell(3, 1, "1")
    ws.cell(3, 2, "BRACKET")
    ws.cell(3, 3, 4)
    ws.cell(3, 4, 1.25)
    ws.cell(4, 1, "2")
    ws.cell(4, 2, "NOQUOTE")
    ws.cell(4, 3, 1)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _clearQuantityKindIssues(job: BomSmartImport) -> BomSmartImport:
    preview = dict(job.preview or {})
    preview["issues"] = [
        x for x in (preview.get("issues") or []) if "数量口径" not in str(x)
    ]
    meta = dict(preview.get("source_meta") or {})
    meta["quantity_kind"] = "unit_usage"
    preview["source_meta"] = meta
    items = []
    for row in preview.get("items") or []:
        item = dict(row)
        item["issues"] = [
            c for c in (item.get("issues") or []) if c != "quantity_kind_unknown"
        ]
        items.append(item)
    preview["items"] = items
    return updateBomSmartImportPreview(job=job, preview=preview)


class BomSmartImportUnitTests(TestCase):
    def test_detect_standard_and_hetero(self):
        self.assertEqual(detectBomWorkbookKind(_standardXlsxBytes()), "standard")
        self.assertEqual(detectBomWorkbookKind(_heteroXlsxBytes()), "heterogeneous")

    def test_parse_standard_rejects_hetero(self):
        with self.assertRaises(Exception) as ctx:
            parseBomWorkbook(_heteroXlsxBytes())
        self.assertEqual(ctx.exception.code, "BOM_IMPORT_NONSTANDARD")

    def test_standard_preview_zero_gemini(self):
        preview, calls, kind = extractBomSmartPreview(
            file_bytes=_standardXlsxBytes(qty="0.015625", price="2"),
            filename="std.xlsx",
        )
        self.assertEqual(kind, "standard_xlsx")
        self.assertEqual(calls, 0)
        self.assertEqual(len(preview["items"]), 1)
        self.assertEqual(preview["items"][0]["quantity"], "0.015625")

    def test_hetero_local_mapping_without_gemini(self):
        preview, calls, kind = extractBomSmartPreview(
            file_bytes=_heteroXlsxBytes(),
            filename="hetero.xlsx",
        )
        self.assertEqual(kind, "hetero_xlsx")
        self.assertEqual(calls, 0)
        parts = {r["part_name"]: r for r in preview["items"]}
        self.assertIn("BRACKET", parts)
        self.assertIn("NOQUOTE", parts)
        self.assertTrue(parts["NOQUOTE"]["price_missing"])
        self.assertFalse(parts["BRACKET"]["price_missing"])
        self.assertIn("cell", parts["BRACKET"]["source"])


class BomSmartImportApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(
            username="smart_admin", password="pass12345", role="admin"
        )
        self.purchase = User.objects.create_user(
            username="smart_purchase", password="pass12345", role="purchase"
        )
        self.customer = Customer.objects.create(name="Smart Cust")
        self.order = Order.objects.create(
            order_no="SMART-ORD-001",
            name="Case",
            customer=self.customer,
            created_by=self.admin,
            delivery_date=timezone.localdate(),
            current_stage=Order.Stage.PURCHASE,
        )
        self.other = Order.objects.create(
            order_no="SMART-ORD-002",
            name="Other",
            customer=self.customer,
            created_by=self.admin,
            delivery_date=timezone.localdate(),
            current_stage=Order.Stage.PURCHASE,
        )

    def test_legacy_import_rejects_nonstandard(self):
        self.client.force_authenticate(user=self.purchase)
        uploaded = SimpleUploadedFile(
            "hetero.xlsx",
            _heteroXlsxBytes(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        res = self.client.post(
            f"/api/orders/{self.order.id}/boms/import-document/",
            {"file": uploaded},
            format="multipart",
        )
        self.assertEqual(res.status_code, 400, res.content)
        self.assertEqual(res.data["code"], "BOM_IMPORT_NONSTANDARD")
        self.assertEqual(Bom.objects.filter(order=self.order).count(), 0)

    @patch("apps.boms.smart_import_service.enqueue_bom_smart_import")
    def test_upload_creates_pending_job(self, mock_enqueue):
        self.client.force_authenticate(user=self.purchase)
        uploaded = SimpleUploadedFile(
            "std.xlsx",
            _standardXlsxBytes(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        res = self.client.post(
            f"/api/orders/{self.order.id}/boms/smart-imports/",
            {"file": uploaded},
            format="multipart",
        )
        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual(res.data["data"]["status"], "pending")
        mock_enqueue.assert_called_once()

    @patch("apps.boms.smart_import_service.enqueue_bom_document_generation")
    @patch("apps.boms.smart_import_service.enqueue_bom_smart_import")
    def test_confirm_idempotent_and_price_missing(self, _enqueue, mock_doc):
        job = createBomSmartImport(
            order=self.order,
            uploaded=SimpleUploadedFile("h.xlsx", _heteroXlsxBytes()),
            actor=self.purchase,
        )
        result = run_bom_smart_import(job.id)
        self.assertTrue(result["ok"], result)
        job.refresh_from_db()
        self.assertEqual(job.status, BomSmartImport.Status.READY)
        pub = publicPreview(job.preview)
        self.assertNotIn("_images", pub)
        self.assertTrue(any(i.get("price_missing") for i in pub["items"]))

        job = _clearQuantityKindIssues(job)
        bom1 = confirmBomSmartImport(job=job, actor=self.purchase)
        bom2 = confirmBomSmartImport(job=job, actor=self.purchase)
        self.assertEqual(bom1.id, bom2.id)
        self.assertEqual(Bom.objects.filter(order=self.order).count(), 1)
        missing = bom1.items.filter(price_missing=True).first()
        self.assertIsNotNone(missing)
        self.assertEqual(missing.unit_price, Decimal("0"))
        self.assertEqual(missing.amount, Decimal("0"))
        priced = bom1.items.filter(price_missing=False, row_type="item").first()
        self.assertIsNotNone(priced)
        self.assertEqual(priced.amount, deriveAmount(priced.quantity, priced.unit_price))

        _name, content = renderBomWorkbook(bom1)
        self.assertTrue(content)

        self.client.force_authenticate(user=self.purchase)
        res = self.client.post(
            f"/api/orders/{self.order.id}/boms/smart-imports/{job.id}/confirm/"
        )
        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual(res.data["data"]["id"], bom1.id)

    @patch("apps.boms.smart_import_service.enqueue_bom_smart_import")
    def test_cross_order_isolation(self, _enqueue):
        job = createBomSmartImport(
            order=self.order,
            uploaded=SimpleUploadedFile("h.xlsx", _heteroXlsxBytes()),
            actor=self.purchase,
        )
        run_bom_smart_import(job.id)
        self.client.force_authenticate(user=self.purchase)
        res = self.client.get(
            f"/api/orders/{self.other.id}/boms/smart-imports/{job.id}/"
        )
        self.assertEqual(res.status_code, 404)

    @patch("apps.boms.smart_import_service.enqueue_bom_smart_import")
    def test_cancel_does_not_create_bom(self, _enqueue):
        job = createBomSmartImport(
            order=self.order,
            uploaded=SimpleUploadedFile("h.xlsx", _heteroXlsxBytes()),
            actor=self.purchase,
        )
        run_bom_smart_import(job.id)
        self.client.force_authenticate(user=self.purchase)
        res = self.client.post(
            f"/api/orders/{self.order.id}/boms/smart-imports/{job.id}/cancel/"
        )
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(res.data["data"]["status"], "cancelled")
        self.assertEqual(Bom.objects.filter(order=self.order).count(), 0)

    @patch("apps.boms.smart_import_service.enqueue_bom_document_generation")
    @patch("apps.boms.smart_import_service.enqueue_bom_smart_import")
    def test_standard_path_precision(self, _enqueue, _doc):
        job = createBomSmartImport(
            order=self.order,
            uploaded=SimpleUploadedFile(
                "std.xlsx", _standardXlsxBytes(qty="0.015625", price="2")
            ),
            actor=self.purchase,
        )
        run_bom_smart_import(job.id)
        job.refresh_from_db()
        bom = confirmBomSmartImport(job=job, actor=self.purchase)
        item = bom.items.filter(row_type="item").first()
        self.assertEqual(item.quantity, Decimal("0.015625"))
        self.assertEqual(item.amount, Decimal("0.031250"))

    def test_price_missing_roundtrip_api(self):
        self.client.force_authenticate(user=self.purchase)
        res = self.client.post(
            f"/api/orders/{self.order.id}/boms/",
            {
                "title": "PM",
                "items": [
                    {
                        "row_type": "item",
                        "part_name": "X",
                        "quantity": "3",
                        "unit_price": "9",
                        "price_missing": True,
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.content)
        item = res.data["data"]["items"][0]
        self.assertTrue(item["price_missing"])
        self.assertEqual(item["unit_price"], "0.000000")
        self.assertEqual(item["amount"], "0.000000")

    @patch("apps.boms.smart_import_service.enqueue_bom_smart_import")
    def test_retry_after_failed(self, mock_enqueue):
        job = createBomSmartImport(
            order=self.order,
            uploaded=SimpleUploadedFile("h.xlsx", _heteroXlsxBytes()),
            actor=self.purchase,
        )
        BomSmartImport.objects.filter(pk=job.id).update(
            status=BomSmartImport.Status.FAILED,
            error="BOM_SMART_AI_FAILED: boom",
        )
        mock_enqueue.reset_mock()
        self.client.force_authenticate(user=self.purchase)
        res = self.client.post(
            f"/api/orders/{self.order.id}/boms/smart-imports/{job.id}/retry/"
        )
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(res.data["data"]["status"], "pending")
        mock_enqueue.assert_called()
