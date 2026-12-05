from datetime import date
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.orders.models import Order
from apps.ordersheets.document_builder import renderOrdersheetWorkbook
from apps.ordersheets.import_parser import OrdersheetImportError, parseOrdersheetWorkbook
from apps.ordersheets.models import Ordersheet, OrdersheetItem
from apps.proformas.models import ProformaInvoice

User = get_user_model()


@override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
)
class OrdersheetImportTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(
            username="os_import_admin", password="pass", role="admin"
        )
        self.customer = Customer.objects.create(name="Import Co", name_en="Import Co")
        self.order = Order.objects.create(
            order_no="OS-IMP-001",
            customer=self.customer,
            customer_seq=1,
            delivery_date=date(2026, 5, 1),
            start_date=date(2026, 4, 1),
            created_by=self.admin,
        )
        self.client.force_authenticate(self.admin)

    def _makeSheet(self, **extra) -> Ordersheet:
        sheet = Ordersheet.objects.create(
            order=self.order,
            customer_display=extra.pop("customer_display", "Import Co Brand"),
            order_date=extra.pop("order_date", date(2026, 4, 1)),
            export_date=extra.pop("export_date", date(2026, 5, 1)),
            note=extra.pop("note", "NOTE-A"),
            design_issue=extra.pop("design_issue", "Design check"),
            created_by=self.admin,
            **extra,
        )
        OrdersheetItem.objects.create(
            ordersheet=sheet,
            line_no=1,
            description="Widget A",
            model_no="WA-1",
            quantity=Decimal("12"),
            spare_quantity=Decimal("2"),
            note_link="http://a",
        )
        OrdersheetItem.objects.create(
            ordersheet=sheet,
            line_no=2,
            description="Widget B",
            model_no="WB-2",
            quantity=Decimal("5"),
            spare_quantity=Decimal("0"),
            note_link="",
        )
        return sheet

    def test_parse_roundtrip_from_render(self):
        sheet = self._makeSheet()
        _filename, content = renderOrdersheetWorkbook(sheet)
        parsed = parseOrdersheetWorkbook(content)
        self.assertEqual(parsed["header"]["customer_display"], "Import Co Brand")
        self.assertEqual(parsed["header"]["order_date"], date(2026, 4, 1))
        self.assertEqual(parsed["header"]["export_date"], date(2026, 5, 1))
        self.assertEqual(parsed["header"]["note"], "NOTE-A")
        self.assertEqual(parsed["header"]["design_issue"], "Design check")
        self.assertEqual(len(parsed["items"]), 2)
        self.assertEqual(parsed["items"][0]["description"], "Widget A")
        self.assertEqual(parsed["items"][0]["model_no"], "WA-1")
        self.assertEqual(parsed["items"][0]["quantity"], Decimal("12"))
        self.assertEqual(parsed["items"][1]["description"], "Widget B")

    def test_parse_rejects_empty_workbook(self):
        from openpyxl import Workbook

        wb = Workbook()
        buf = BytesIO()
        wb.save(buf)
        with self.assertRaises(OrdersheetImportError) as ctx:
            parseOrdersheetWorkbook(buf.getvalue())
        self.assertEqual(ctx.exception.code, "ORDERSHEET_IMPORT_EMPTY")

    @patch("apps.ordersheets.import_service.enqueue_ordersheet_document_generation")
    def test_import_api_replaces_items_and_queues_generate(self, mock_enqueue):
        sheet = self._makeSheet()
        # Build a different workbook from a temp sheet snapshot
        sheet.customer_display = "New Brand"
        sheet.note = "NOTE-B"
        sheet.save(update_fields=["customer_display", "note", "updated_at"])
        sheet.items.all().delete()
        OrdersheetItem.objects.create(
            ordersheet=sheet,
            line_no=1,
            description="Imported Only",
            model_no="IMP-9",
            quantity=Decimal("99"),
            spare_quantity=Decimal("1"),
            note_link="http://imp",
        )
        _filename, content = renderOrdersheetWorkbook(sheet)

        # Restore older DB state so import must overwrite
        sheet.customer_display = "Old Brand"
        sheet.note = "OLD"
        sheet.save(update_fields=["customer_display", "note", "updated_at"])
        sheet.items.all().delete()
        OrdersheetItem.objects.create(
            ordersheet=sheet,
            line_no=1,
            description="Stale",
            model_no="OLD",
            quantity=Decimal("1"),
        )

        upload = SimpleUploadedFile(
            "os.xlsx",
            content,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        with self.captureOnCommitCallbacks(execute=True):
            res = self.client.post(
                f"/api/ordersheets/{sheet.id}/import-document/",
                {"file": upload},
                format="multipart",
            )
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["code"], "OK")
        data = res.data["data"]
        self.assertEqual(data["customer_display"], "New Brand")
        self.assertEqual(data["note"], "NOTE-B")
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["items"][0]["description"], "Imported Only")
        self.assertEqual(data["items"][0]["model_no"], "IMP-9")
        self.assertEqual(Decimal(str(data["items"][0]["quantity"])), Decimal("99"))
        self.assertEqual(data["generation_status"], Ordersheet.GenerationStatus.PENDING)
        mock_enqueue.assert_called_once_with(sheet.id, self.admin.id)

        sheet.refresh_from_db()
        self.assertEqual(sheet.items.count(), 1)
        self.assertEqual(sheet.items.first().description, "Imported Only")

    def test_import_api_rejects_non_xlsx(self):
        sheet = self._makeSheet()
        upload = SimpleUploadedFile("os.txt", b"hello", content_type="text/plain")
        res = self.client.post(
            f"/api/ordersheets/{sheet.id}/import-document/",
            {"file": upload},
            format="multipart",
        )
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["code"], "ORDERSHEET_IMPORT_INVALID_TEMPLATE")
        self.assertEqual(sheet.items.count(), 2)

    @patch("apps.ordersheets.import_service.enqueue_ordersheet_document_generation")
    def test_import_then_prefill_proforma(self, mock_enqueue):
        sheet = self._makeSheet()
        _filename, content = renderOrdersheetWorkbook(sheet)

        # wipe and import
        sheet.items.all().delete()
        OrdersheetItem.objects.create(
            ordersheet=sheet,
            line_no=1,
            description="WillBeReplaced",
            quantity=Decimal("1"),
        )
        upload = SimpleUploadedFile(
            "os.xlsx",
            content,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        with self.captureOnCommitCallbacks(execute=True):
            imported = self.client.post(
                f"/api/ordersheets/{sheet.id}/import-document/",
                {"file": upload},
                format="multipart",
            )
        self.assertEqual(imported.status_code, 200, imported.data)

        created = self.client.post(
            f"/api/orders/{self.order.id}/proforma-invoices/",
            {"prefill_from_ordersheet": True, "status": "draft"},
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        items = created.data["data"]["items"]
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["model_name"], "Widget A")
        self.assertEqual(items[0].get("specification") or "", "")
        self.assertEqual(Decimal(str(items[0]["quantity"])), Decimal("14"))
        self.assertEqual(items[1]["model_name"], "Widget B")
        self.assertTrue(ProformaInvoice.objects.filter(order=self.order).exists())
        mock_enqueue.assert_called()
