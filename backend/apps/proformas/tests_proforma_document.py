from datetime import date
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from openpyxl import load_workbook

from apps.catalog.models import Customer, Product
from apps.inventory.models import StockItem
from apps.orders.models import Order, StageAttachment
from apps.proformas.document_builder import (
    FIRST_DATA_ROW,
    generateAndAttachProformaDocument,
    renderProformaWorkbook,
)
from apps.proformas.models import ProformaInvoice, ProformaInvoiceItem

User = get_user_model()


class ProformaDocumentBuilderTests(TestCase):
    def setUp(self):
        self.customer = Customer.objects.create(
            name="Doc客户",
            name_en="Doc Customer",
            contact="Kim",
            phone="010-1111",
            address_en="Seoul ADD",
        )
        self.admin = User.objects.create_user(username="pi_doc", password="pass", role="admin")
        self.order = Order.objects.create(
            order_no="S260803-01",
            customer=self.customer,
            customer_seq=1,
            delivery_date=date.today(),
            created_by=self.admin,
        )
        product = Product.objects.create(code="PI-DOC", name="Forming Lamp")
        self.stock = StockItem.objects.create(
            product=product, quantity=10, model_no="TYPE-A", specification="12V"
        )

    def _make_proforma(self, item_count: int) -> ProformaInvoice:
        pi = ProformaInvoice.objects.create(
            order=self.order,
            customer=self.customer,
            pi_no="RE-PI-260908",
            issue_date=date(2026, 9, 8),
            customer_name="Doc Customer",
            customer_contact="Kim",
            customer_phone="010-1111",
            customer_fax="02-9999",
            customer_address="Seoul ADD",
            logistics_note="국제물류 / 송금방식 확인중…",
            offer_note="We take the pleasure in offering you as follows :",
            payment_terms="1. Payment Terms : TT in Advance",
            remark="Handle with care",
            created_by=self.admin,
        )
        for i in range(item_count):
            ProformaInvoiceItem.objects.create(
                proforma=pi,
                line_no=i + 1,
                stock_item=self.stock if i == 0 else None,
                model_name=f"MODEL-{i + 1}",
                specification=f"SPEC-{i + 1}",
                end_customer="EC",
                quantity=Decimal(str(10 + i)),
                unit_price=Decimal("12.500"),
                real_price=Decimal("10.000"),
                remark=f"R{i + 1}",
            )
        return pi

    def _assert_workbook(self, item_count: int):
        pi = self._make_proforma(item_count)
        filename, content = renderProformaWorkbook(pi)
        self.assertTrue(filename.endswith(".xlsx"))
        wb = load_workbook(BytesIO(content))
        ws = wb.active

        last_data = FIRST_DATA_ROW + item_count - 1
        total_row = last_data + 1

        self.assertEqual(ws["C8"].value, "RE-PI-260908")
        self.assertEqual(ws["C10"].value, "Doc Customer")
        self.assertIn("TEL", str(ws["C12"].value or ""))
        self.assertIn("FAX", str(ws["C12"].value or ""))
        self.assertEqual(ws["C13"].value, "Seoul ADD")
        # F8 logistics dual-color rich text (or string containing sample phrase)
        f8 = str(ws["F8"].value or "")
        self.assertIn("국제물류", f8)
        self.assertIn("송금방식", f8)
        # Offer line stays above the table (sample A14)
        self.assertIn("pleasure in offering", str(ws["A14"].value or ""))

        for idx in range(item_count):
            row = FIRST_DATA_ROW + idx
            self.assertEqual(ws[f"A{row}"].value, idx + 1)
            self.assertEqual(ws[f"B{row}"].value, f"MODEL-{idx + 1}")
            self.assertEqual(ws[f"D{row}"].value, f"SPEC-{idx + 1}")
            self.assertEqual(ws[f"G{row}"].value, float(10 + idx))
            self.assertEqual(ws[f"H{row}"].value, 12.5)
            self.assertEqual(ws[f"K{row}"].value, 10.0)
            self.assertEqual(ws[f"I{row}"].value, f"=H{row}*G{row}")
            self.assertEqual(ws[f"L{row}"].value, f"=K{row}*G{row}")
            self.assertEqual(ws[f"M{row}"].value, f"=H{row}-K{row}")
            self.assertEqual(ws[f"N{row}"].value, f"=M{row}*G{row}")
            self.assertEqual(ws[f"O{row}"].value, f'=IF(K{row}=0,"",H{row}/K{row}-1)')
            self.assertIn(f"B{row}:C{row}", {str(r) for r in ws.merged_cells.ranges})

        self.assertEqual(ws[f"A{total_row}"].value, "Total(￥)")
        self.assertEqual(
            ws[f"G{total_row}"].value, f"=SUM(G{FIRST_DATA_ROW}:G{last_data})"
        )
        self.assertEqual(
            ws[f"I{total_row}"].value, f"=SUM(I{FIRST_DATA_ROW}:I{last_data})"
        )
        self.assertEqual(
            ws[f"O{total_row}"].value,
            f'=IF(I{total_row}=0,"",N{total_row}/I{total_row})',
        )
        self.assertIn(f"A{total_row}:F{total_row}", {str(r) for r in ws.merged_cells.ranges})

        print_area = (ws.print_area or "").replace("$", "")
        if "!" in print_area:
            print_area = print_area.split("!", 1)[1]
        self.assertTrue(
            print_area.startswith("A1:J"),
            f"unexpected print_area={ws.print_area!r}",
        )
        end_ref = print_area.split(":")[-1]
        self.assertTrue(end_ref.startswith("J"), f"print end not J: {end_ref}")
        self.assertFalse(end_ref.startswith("K"))

        # Footer relative to Total (sample offsets)
        payment_row = total_row + 4
        remark_label_row = total_row + 5
        sign_row = total_row + 7
        self.assertIn("Payment Terms", str(ws[f"A{payment_row}"].value or ""))
        self.assertEqual(ws[f"I{payment_row}"].value, f"=I{total_row}/2")
        self.assertIn("Remark", str(ws[f"A{remark_label_row}"].value or ""))
        self.assertEqual(ws[f"A{sign_row}"].value, "Doc Customer")
        # Header/body fonts stay Nanum Square from sample template
        self.assertEqual(ws["A6"].font.name, "나눔스퀘어_ac")
        self.assertEqual(ws["C8"].font.name, "나눔스퀘어_ac")
        return ws

    def test_default_logistics_rich_text(self):
        pi = self._make_proforma(1)
        pi.logistics_note = ""
        pi.save(update_fields=["logistics_note"])
        _, content = renderProformaWorkbook(pi)
        wb = load_workbook(BytesIO(content), rich_text=True)
        f8 = wb.active["F8"].value
        text = str(f8)
        self.assertIn("국제물류", text)
        self.assertIn("송금방식 확인중", text)
        # dual-color: second run red
        from openpyxl.cell.rich_text import CellRichText, TextBlock

        self.assertIsInstance(f8, CellRichText)
        blocks = [p for p in f8 if isinstance(p, TextBlock)]
        self.assertTrue(blocks)
        self.assertEqual(blocks[0].font.color.rgb, "FFFF0000")

    def test_template_load_has_no_residual_images(self):
        from apps.proformas.document_builder import _loadTemplate

        wb = _loadTemplate()
        self.assertEqual(len(wb.active._images), 0)

    def test_workbook_without_images_has_no_drawings(self):
        import zipfile

        pi = self._make_proforma(2)
        _, content = renderProformaWorkbook(pi)
        with zipfile.ZipFile(BytesIO(content)) as zf:
            names = zf.namelist()
        self.assertFalse(any(n.startswith("xl/media/") for n in names))
        self.assertFalse(any(n.startswith("xl/drawings/") for n in names))
        wb = load_workbook(BytesIO(content))
        self.assertEqual(len(wb.active._images), 0)

    def test_uploaded_image_embedded_over_stock(self):
        from django.core.files.base import ContentFile
        from PIL import Image

        from apps.proformas.models import ProformaImage

        pi = self._make_proforma(1)
        item = pi.items.first()
        buf = BytesIO()
        Image.new("RGB", (40, 30), color=(200, 10, 10)).save(buf, format="PNG")
        img = ProformaImage(proforma=pi, width=40, height=30)
        img.file.save("pi_test.png", ContentFile(buf.getvalue()), save=False)
        img.save()
        item.image = img
        item.save(update_fields=["image"])

        _, content = renderProformaWorkbook(pi)
        wb = load_workbook(BytesIO(content))
        self.assertEqual(len(wb.active._images), 1)

    def test_title_rich_text_preserves_newline(self):
        """A1 must keep EN/CN split via xml:space on the newline run (sample layout)."""
        import re
        import zipfile

        from openpyxl.cell.rich_text import CellRichText, TextBlock

        pi = self._make_proforma(1)
        _, content = renderProformaWorkbook(pi)

        with zipfile.ZipFile(BytesIO(content)) as zf:
            sheet_xml = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
        bare_ws = [
            m.group(0)
            for m in re.finditer(r"<t>([^<]*)</t>", sheet_xml)
            if m.group(1) and m.group(1) != m.group(1).strip()
        ]
        self.assertEqual(
            bare_ws,
            [],
            f"whitespace text nodes missing xml:space: {bare_ws!r}",
        )

        wb = load_workbook(BytesIO(content), rich_text=True)
        a1 = wb.active["A1"].value
        self.assertIsInstance(a1, CellRichText)
        parts = list(a1)
        self.assertGreaterEqual(len(parts), 3)
        texts = [getattr(p, "text", str(p)) for p in parts]
        self.assertEqual(texts[0], "DONGGUAN RYSEN ELECTRONIC TECHNOLOGY CO., LTD.")
        self.assertEqual(texts[1], "\n")
        self.assertEqual(texts[2], "东莞市瑞蕴电子科技有限公司")
        sizes = []
        for p in parts[:3]:
            if isinstance(p, TextBlock) and p.font is not None:
                sizes.append(p.font.sz)
            else:
                sizes.append(None)
        # first and third runs carry sz; newline run is TextBlock with sz=28
        self.assertEqual(sizes[0], 36.0)
        self.assertEqual(sizes[1], 28.0)
        self.assertEqual(sizes[2], 18.0)

    def test_workbook_one_item(self):
        self._assert_workbook(1)

    def test_workbook_five_items(self):
        self._assert_workbook(5)

    def test_workbook_more_than_five_items(self):
        self._assert_workbook(7)

    @override_settings(
        DEFAULT_FILE_STORAGE="django.core.files.storage.FileSystemStorage",
        MEDIA_ROOT="/tmp/pi_test_media",
    )
    @patch("apps.proformas.document_builder.enqueue_attachment_pdf_conversion")
    def test_generate_replaces_previous_attachment(self, enqueue_pdf):
        pi = self._make_proforma(2)
        ids1 = generateAndAttachProformaDocument(pi.id, self.admin.id)
        self.assertEqual(len(ids1), 1)
        first_id = ids1[0]
        self.assertTrue(StageAttachment.objects.filter(pk=first_id).exists())

        ids2 = generateAndAttachProformaDocument(pi.id, self.admin.id)
        self.assertEqual(len(ids2), 1)
        self.assertFalse(StageAttachment.objects.filter(pk=first_id).exists())
        self.assertTrue(StageAttachment.objects.filter(pk=ids2[0]).exists())
        att = StageAttachment.objects.get(pk=ids2[0])
        self.assertEqual(att.display_zone, StageAttachment.DisplayZone.PROFORMA)
        self.assertEqual(att.stage, Order.Stage.ORDER)
        self.assertIn(f"[proforma:{pi.id}]", att.original_name)
        pi.refresh_from_db()
        self.assertEqual(pi.generation_status, ProformaInvoice.GenerationStatus.DONE)
        enqueue_pdf.assert_called()
