from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.urls import reverse
from openpyxl import Workbook
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.orders.extractors import extractPurchasePoFromXlsx
from apps.orders.models import Order, PurchasePoExtract, StageAttachment
from apps.orders.purchase_po_extract import (
    backfillPurchasePoExtractsForOrder,
    run_purchase_po_extract,
    schedulePurchasePoExtract,
)


User = get_user_model()


def _buildPoXlsxBytes(
    *,
    po_no="RYSEN07518",
    supplier="江门市威葳环保科技有限公司",
    attr_header="THICKNESS",
    lines=None,
) -> bytes:
    lines = lines or [
        {
            "item": 1,
            "product": "SMD Forming Lamp WW601",
            "description": "420MM*45MM PCB",
            "attr": "按图纸",
            "pn": "WW601",
            "unit": "PCS",
            "qty": 7150,
            "price": 3.038,
            "amount": 21721.7,
            "delivery": date(2026, 4, 8),
        },
        {
            "item": 2,
            "product": "PCB WW037",
            "description": "Middle Stick",
            "attr": "按新图纸",
            "pn": "WW037",
            "unit": "PCS",
            "qty": 1100,
            "price": 1.756,
            "amount": 1931.6,
            "delivery": date(2026, 4, 8),
        },
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = "BCSP000001"
    ws["A2"] = "Dongguan RYSEN Electronic Technology Co., Ltd."
    ws["A4"] = f"P.O. No:  {po_no}"
    ws["D4"] = f"TO: {supplier}"
    ws["A6"] = "EFFECTIVE DATE : 2026-3-26"
    ws["A8"] = "P.R. No:   RY-DL-SI-26-001"
    ws["A10"] = " VENDOR CODE :  "
    ws["C10"] = " PAYMENT TERM:  CASH BEFORE SHIP OUT "
    ws["H10"] = " SALES TERM:  DOOR TO DOOR         SHIP VIA:   EXPRESS             CURRENCY:RMB"
    ws["A11"] = "ITEM"
    ws["B11"] = "Product"
    ws["C11"] = "DESCRIPTION"
    ws["E11"] = attr_header
    ws["F11"] = "SUPPLIER P/N"
    ws["H11"] = "UNIT"
    ws["I11"] = "QUANTITY"
    ws["J11"] = "UNIT PRICE"
    ws["K11"] = "AMOUNT"
    ws["L11"] = "DELIVERY DATE"
    for idx, row in enumerate(lines):
        r = 12 + idx
        ws[f"A{r}"] = row["item"]
        ws[f"B{r}"] = row["product"]
        ws[f"C{r}"] = row["description"]
        ws[f"E{r}"] = row["attr"]
        ws[f"F{r}"] = row["pn"]
        ws[f"H{r}"] = row["unit"]
        ws[f"I{r}"] = row["qty"]
        ws[f"J{r}"] = row["price"]
        ws[f"K{r}"] = row["amount"]
        ws[f"L{r}"] = row["delivery"]
    total_row = 12 + len(lines) + 2
    ws[f"A{total_row}"] = "TOTAL AMOUNT: "
    ws[f"K{total_row}"] = sum(float(x["amount"]) for x in lines)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


@override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
)
class PurchasePoExtractTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="po_admin", password="pass", role="admin"
        )
        self.customer_user = User.objects.create_user(
            username="po_cust",
            password="pass",
            role="customer",
            customer=Customer.objects.create(name="C1"),
        )
        self.customer = Customer.objects.create(name="PO Cust")
        self.order = Order.objects.create(
            order_no="RY-DL-SI-26-001",
            customer=self.customer,
            delivery_date=date(2026, 4, 10),
            created_by=self.admin,
            current_stage=Order.Stage.PURCHASE,
        )
        self.client = APIClient()

    def _attach(self, content: bytes, name="po.xlsx", zone="panel"):
        att = StageAttachment(
            order=self.order,
            stage=Order.Stage.PURCHASE,
            original_name=name,
            is_image=False,
            display_zone=zone,
            uploaded_by=self.admin,
        )
        att.file.save(name, ContentFile(content), save=True)
        return att

    def test_extractor_reads_header_and_lines(self):
        raw = _buildPoXlsxBytes()
        from tempfile import NamedTemporaryFile

        with NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
            tmp.write(raw)
            tmp_path = tmp.name
        try:
            draft = extractPurchasePoFromXlsx(tmp_path)
        finally:
            Path(tmp_path).unlink(missing_ok=True)
        self.assertIn("07518", draft.po_no)
        self.assertIn("威葳", draft.supplier_name)
        self.assertEqual(draft.currency, "RMB")
        self.assertEqual(len(draft.lines), 2)
        self.assertEqual(draft.lines[0].product, "SMD Forming Lamp WW601")
        self.assertEqual(draft.lines[0].quantity, Decimal("7150"))
        self.assertEqual(draft.lines[0].unit_price, Decimal("3.038"))

    @patch("apps.orders.purchase_po_extract.enqueue_purchase_po_extract")
    def test_schedule_dedupes_same_hash(self, mock_enqueue):
        raw = _buildPoXlsxBytes()
        a1 = self._attach(raw, name="a.xlsx", zone="panel")
        schedulePurchasePoExtract(a1.id)
        mock_enqueue.assert_called_once()
        extract = PurchasePoExtract.objects.get(attachment=a1)
        # simulate done
        extract.status = PurchasePoExtract.Status.DONE
        extract.po_no = "RYSEN07518"
        extract.supplier_name = "江门市威葳环保科技有限公司"
        extract.save()
        PurchasePoExtract.objects.filter(pk=extract.pk).update(
            status=PurchasePoExtract.Status.DONE
        )
        # run extract to create lines
        with patch(
            "apps.orders.purchase_po_extract.materializeStorageFile"
        ) as mat:
            from tempfile import NamedTemporaryFile

            with NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
                tmp.write(raw)
                tmp_path = tmp.name
            mat.return_value = (tmp_path, False)
            try:
                # reset to pending for runner
                extract.status = PurchasePoExtract.Status.PENDING
                extract.save(update_fields=["status"])
                result = run_purchase_po_extract(extract.id)
            finally:
                Path(tmp_path).unlink(missing_ok=True)
        self.assertTrue(result.get("ok"))
        extract.refresh_from_db()
        self.assertEqual(extract.status, PurchasePoExtract.Status.DONE)
        self.assertEqual(extract.lines.count(), 2)

        mock_enqueue.reset_mock()
        a2 = self._attach(raw, name="b.xlsx", zone="bom")
        schedulePurchasePoExtract(a2.id)
        mock_enqueue.assert_not_called()
        skipped = PurchasePoExtract.objects.get(attachment=a2)
        self.assertEqual(skipped.status, PurchasePoExtract.Status.SKIPPED_DUPLICATE)
        # still only one done extract with lines
        self.assertEqual(
            PurchasePoExtract.objects.filter(
                order=self.order, status=PurchasePoExtract.Status.DONE
            ).count(),
            1,
        )

    def test_list_api_hides_from_customer(self):
        raw = _buildPoXlsxBytes()
        att = self._attach(raw)
        PurchasePoExtract.objects.create(
            order=self.order,
            attachment=att,
            file_sha256="abc",
            po_no="RYSEN07518",
            supplier_name="威葳",
            status=PurchasePoExtract.Status.DONE,
        )
        url = reverse("purchase_po_extracts", kwargs={"order_id": self.order.id})
        self.client.force_authenticate(self.customer_user)
        res = self.client.get(url)
        self.assertEqual(res.status_code, 403)

        self.client.force_authenticate(self.admin)
        res2 = self.client.get(url)
        self.assertEqual(res2.status_code, 200)
        self.assertEqual(len(res2.json()["data"]), 1)
        self.assertEqual(res2.json()["data"][0]["po_no"], "RYSEN07518")

    def test_real_sample_files_if_present(self):
        base = Path(
            r"c:\Users\ROG STRIX\Desktop\采购资料\RY-DL-SI-26-001-SI FORMING LAMP 7 TYPE 14600PCS"
            r"\RY-DL-SI-26-001-SI FORMING LAMP 7 TYPE 14600PCS"
        )
        sample = base / "07518威葳3-26.xlsx"
        if not sample.is_file():
            self.skipTest("sample PO xlsx not on disk")
        draft = extractPurchasePoFromXlsx(sample)
        self.assertIn("07518", draft.po_no.replace(" ", ""))
        self.assertGreaterEqual(len(draft.lines), 8)
        self.assertEqual(draft.lines[0].quantity, Decimal("7150"))

    @patch("apps.orders.purchase_po_extract.enqueue_purchase_po_extract")
    def test_backfill_queues_missing_and_skips_done(self, mock_enqueue):
        raw = _buildPoXlsxBytes()
        missing = self._attach(raw, name="missing.xlsx", zone="panel")
        done_att = self._attach(_buildPoXlsxBytes(po_no="RYSEN09999"), name="done.xlsx", zone="bom")
        PurchasePoExtract.objects.create(
            order=self.order,
            attachment=done_att,
            file_sha256="donehash",
            status=PurchasePoExtract.Status.DONE,
        )
        result = backfillPurchasePoExtractsForOrder(self.order.id)
        self.assertGreaterEqual(result["queued"], 1)
        self.assertGreaterEqual(result["skipped"], 1)
        self.assertTrue(
            PurchasePoExtract.objects.filter(attachment=missing).exists()
        )
        mock_enqueue.assert_called()

    @patch("apps.orders.purchase_po_extract.enqueue_purchase_po_extract")
    def test_backfill_resets_failed(self, mock_enqueue):
        raw = _buildPoXlsxBytes()
        att = self._attach(raw, name="failed.xlsx")
        extract = PurchasePoExtract.objects.create(
            order=self.order,
            attachment=att,
            file_sha256="failhash",
            status=PurchasePoExtract.Status.FAILED,
            error="HEADER_NOT_FOUND",
        )
        result = backfillPurchasePoExtractsForOrder(self.order.id)
        self.assertEqual(result["failed_reset"], 1)
        self.assertGreaterEqual(result["queued"], 1)
        extract.refresh_from_db()
        self.assertEqual(extract.status, PurchasePoExtract.Status.PENDING)
        self.assertEqual(extract.error, "")
        mock_enqueue.assert_called_with(extract.id)

    def test_backfill_api_customer_forbidden(self):
        url = reverse(
            "purchase_po_extracts_backfill", kwargs={"order_id": self.order.id}
        )
        self.client.force_authenticate(self.customer_user)
        res = self.client.post(url)
        self.assertEqual(res.status_code, 403)

        self.client.force_authenticate(self.admin)
        with patch(
            "apps.orders.views.backfillPurchasePoExtractsForOrder",
            return_value={"queued": 0, "skipped": 0, "failed_reset": 0},
        ):
            res2 = self.client.post(url)
        self.assertEqual(res2.status_code, 200)
        self.assertEqual(res2.json()["data"]["queued"], 0)

    def test_list_api_only_purchase_or_admin(self):
        list_url = reverse(
            "purchase_po_extracts", kwargs={"order_id": self.order.id}
        )
        purchase = User.objects.create_user(
            username="po_purchase", password="pass", role="purchase"
        )
        warehouse = User.objects.create_user(
            username="po_wh", password="pass", role="warehouse"
        )

        self.client.force_authenticate(warehouse)
        self.assertEqual(self.client.get(list_url).status_code, 403)

        self.client.force_authenticate(purchase)
        self.assertEqual(self.client.get(list_url).status_code, 200)

        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.get(list_url).status_code, 200)

    def test_sample_price_sheet_get_put_and_permission(self):
        url = reverse("purchase_sample_prices", kwargs={"order_id": self.order.id})
        warehouse = User.objects.create_user(
            username="po_wh2", password="pass", role="warehouse"
        )
        self.client.force_authenticate(warehouse)
        self.assertEqual(self.client.get(url).status_code, 403)

        self.client.force_authenticate(self.admin)
        empty = self.client.get(url)
        self.assertEqual(empty.status_code, 200)
        self.assertEqual(empty.json()["data"]["image_html"], "")

        payload = {"image_html": '<p><img src="/media/sample.png"></p>'}
        saved = self.client.put(url, payload, format="json")
        self.assertEqual(saved.status_code, 200)
        data = saved.json()["data"]
        self.assertIn("img", data["image_html"])

        again = self.client.get(url)
        self.assertEqual(again.status_code, 200)
        self.assertIn("img", again.json()["data"]["image_html"])

    def test_delete_failed_extract_only(self):
        url_tpl = "purchase_po_extract_delete"
        att_fail = self._attach(_buildPoXlsxBytes(), name="fail.xlsx")
        failed = PurchasePoExtract.objects.create(
            order=self.order,
            attachment=att_fail,
            file_sha256="faildel",
            status=PurchasePoExtract.Status.FAILED,
            error="HEADER_NOT_FOUND",
        )
        att_done = self._attach(_buildPoXlsxBytes(po_no="OTHER"), name="done.xlsx")
        done = PurchasePoExtract.objects.create(
            order=self.order,
            attachment=att_done,
            file_sha256="donedel",
            status=PurchasePoExtract.Status.DONE,
        )

        warehouse = User.objects.create_user(
            username="po_wh3", password="pass", role="warehouse"
        )
        del_url = reverse(url_tpl, kwargs={"order_id": self.order.id, "extract_id": failed.id})
        self.client.force_authenticate(warehouse)
        self.assertEqual(self.client.delete(del_url).status_code, 403)

        self.client.force_authenticate(self.admin)
        done_url = reverse(url_tpl, kwargs={"order_id": self.order.id, "extract_id": done.id})
        self.assertEqual(self.client.delete(done_url).status_code, 400)

        res = self.client.delete(del_url)
        self.assertEqual(res.status_code, 200)
        self.assertFalse(PurchasePoExtract.objects.filter(pk=failed.id).exists())
        self.assertTrue(PurchasePoExtract.objects.filter(pk=done.id).exists())
