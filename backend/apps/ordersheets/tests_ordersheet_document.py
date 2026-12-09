from datetime import date
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from openpyxl import load_workbook
from PIL import Image

from apps.catalog.models import Customer
from apps.orders.models import Order, StageAttachment
from apps.ordersheets.document_builder import (
    DEFAULT_ROW_HEIGHT,
    DESIGN_ISSUE_MIN_HEIGHT,
    FIRST_DATA_ROW,
    generateAndAttachOrdersheetDocument,
    renderOrdersheetWorkbook,
)
from apps.ordersheets.models import Ordersheet, OrdersheetImage, OrdersheetItem


User = get_user_model()


def _png_bytes():
    buf = BytesIO()
    Image.new("RGB", (40, 40), color=(10, 80, 160)).save(buf, format="PNG")
    return buf.getvalue()


@override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
)
class OrdersheetDocumentBuilderTests(TestCase):
    def setUp(self):
        self.customer = Customer.objects.create(name="HM", name_en="HELLOMISTERLEE")
        self.admin = User.objects.create_user(
            username="os_doc", password="pass", role="admin"
        )
        self.order = Order.objects.create(
            order_no="RY-DL-HM-26-001X",
            customer=self.customer,
            customer_seq=1,
            delivery_date=date(2026, 4, 10),
            start_date=date(2026, 3, 1),
            created_by=self.admin,
        )

    def _make_sheet(self, item_count: int) -> Ordersheet:
        sheet = Ordersheet.objects.create(
            order=self.order,
            customer_display="HELLOMISTERLEE(HKM)",
            order_date=date(2026, 3, 1),
            export_date=date(2026, 4, 10),
            note="HAEJOO 1DAY",
            design_issue="Check LED polarity",
            created_by=self.admin,
        )
        for i in range(item_count):
            OrdersheetItem.objects.create(
                ordersheet=sheet,
                line_no=i + 1,
                description=f"PART-{i + 1}",
                model_no=f"M-{i + 1}",
                quantity=Decimal(str(10 + i)),
                spare_quantity=Decimal("1"),
                note_link=f"http://ex/{i + 1}",
            )
        return sheet

    def test_render_headers_items_and_design_issue(self):
        sheet = self._make_sheet(3)
        filename, content = renderOrdersheetWorkbook(sheet)
        self.assertTrue(filename.endswith(".xlsx"))
        wb = load_workbook(BytesIO(content))
        ws = wb.active

        self.assertEqual(ws["D2"].value, "HELLOMISTERLEE(HKM)")
        self.assertEqual(ws["E2"].value, "RY-DL-HM-26-001X")
        self.assertEqual(ws["F2"].value.date() if hasattr(ws["F2"].value, "date") else ws["F2"].value, date(2026, 3, 1))
        self.assertEqual(ws["G2"].value.date() if hasattr(ws["G2"].value, "date") else ws["G2"].value, date(2026, 4, 10))
        self.assertEqual(ws["H2"].value, "HAEJOO 1DAY")

        for idx in range(3):
            row = FIRST_DATA_ROW + idx
            self.assertEqual(ws[f"A{row}"].value, idx + 1)
            self.assertEqual(ws[f"B{row}"].value, f"PART-{idx + 1}")
            self.assertEqual(ws[f"E{row}"].value, f"M-{idx + 1}")
            self.assertEqual(ws[f"F{row}"].value, float(10 + idx))
            self.assertEqual(ws[f"G{row}"].value, 1.0)
            self.assertEqual(ws[f"H{row}"].value, f"http://ex/{idx + 1}")
            merges = {str(r) for r in ws.merged_cells.ranges}
            self.assertIn(f"B{row}:C{row}", merges)
            self.assertIn(f"H{row}:I{row}", merges)

        # 3 data rows → design label shifts by +2 from template row 7
        design_label = 9
        design_start = 10
        self.assertEqual(ws[f"A{design_label}"].value, "Design Issue")
        self.assertEqual(ws[f"A{design_start}"].value, "Check LED polarity")
        merges = {str(r) for r in ws.merged_cells.ranges}
        self.assertIn(f"A{design_label}:I{design_label}", merges)
        self.assertIn(f"A{design_start}:I{design_start + 2}", merges)
        self.assertIn(f"A1:I{design_start + 2}", (ws.print_area or "").replace("$", ""))

    def test_long_design_issue_raises_row_height(self):
        sheet = self._make_sheet(1)
        sheet.design_issue = "\n".join(
            [
                "1、眼睛的尺寸修改",
                "2、脖子的长度修改",
                "3、请添加棉花，让翅膀的腋下部分不要翘起，并在下方10mm处用线固定翅膀。" * 2,
                "4、五金件更换",
                "5、标签变更，请使用亮面材料进行丝印",
            ]
        )
        sheet.save(update_fields=["design_issue"])
        _filename, content = renderOrdersheetWorkbook(sheet)
        wb = load_workbook(BytesIO(content))
        ws = wb.active
        design_content = 10  # 1 data row → no shift from template
        self.assertEqual(ws[f"A{design_content}"].value, sheet.design_issue)
        self.assertTrue(ws[f"A{design_content}"].alignment.wrap_text)
        height = ws.row_dimensions[design_content].height or 0
        self.assertGreater(height, DESIGN_ISSUE_MIN_HEIGHT)
        self.assertGreater(height, DEFAULT_ROW_HEIGHT)

    @patch("apps.ordersheets.document_builder.enqueue_attachment_pdf_conversion")
    def test_generate_attaches_ordersheet_zone(self, mock_pdf):
        sheet = self._make_sheet(1)
        ids = generateAndAttachOrdersheetDocument(sheet.id, self.admin.id)
        self.assertEqual(len(ids), 1)
        att = StageAttachment.objects.get(pk=ids[0])
        self.assertEqual(att.display_zone, StageAttachment.DisplayZone.ORDERSHEET)
        self.assertEqual(att.stage, Order.Stage.ORDER)
        self.assertIn(f"[ordersheet:{sheet.id}]", att.original_name)
        sheet.refresh_from_db()
        self.assertEqual(sheet.generation_status, Ordersheet.GenerationStatus.DONE)
        mock_pdf.assert_called_once_with(att.id)

        # regenerate replaces previous
        ids2 = generateAndAttachOrdersheetDocument(sheet.id, self.admin.id)
        self.assertEqual(len(ids2), 1)
        self.assertEqual(
            StageAttachment.objects.filter(
                order=self.order,
                display_zone=StageAttachment.DisplayZone.ORDERSHEET,
            ).count(),
            1,
        )
