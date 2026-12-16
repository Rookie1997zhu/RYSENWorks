"""删除 Ordersheet / PI 时，系统为它生成的文件一并清理；生成途中删除不留文件。"""
from datetime import date
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.orders.models import Order, StageAttachment
from apps.ordersheets import document_builder as sheet_builder
from apps.ordersheets.models import Ordersheet, OrdersheetItem
from apps.proformas import document_builder as pi_builder
from apps.proformas.models import ProformaInvoice, ProformaInvoiceItem

User = get_user_model()
Zone = StageAttachment.DisplayZone


@override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
)
class DocumentDeleteTests(TestCase):
    def setUp(self):
        self.customer = Customer.objects.create(name="Del C")
        self.admin = User.objects.create_user(username="doc_del", password="pass", role="admin")
        self.order = Order.objects.create(
            order_no="DEL-1",
            customer=self.customer,
            customer_seq=1,
            delivery_date=date(2027, 1, 15),
            created_by=self.admin,
        )
        self.client = APIClient()
        self.client.force_authenticate(self.admin)

    def _attach(self, name, zone):
        att = StageAttachment(
            order=self.order,
            stage=Order.Stage.ORDER,
            original_name=name,
            display_zone=zone,
            uploaded_by=self.admin,
        )
        att.file.save("a.xlsx", ContentFile(b"x"), save=False)
        att.preview_pdf.save("a.pdf", ContentFile(b"p"), save=False)
        att.save()
        return att

    def _assertOnlyOwnFilesRemoved(self, url, own, kept):
        names = [own.file.name, own.preview_pdf.name]
        with self.captureOnCommitCallbacks(execute=True):
            res = self.client.delete(url)
        self.assertEqual(res.status_code, 200, res.content)
        self.assertFalse(StageAttachment.objects.filter(pk=own.pk).exists())
        for name in names:
            self.assertFalse(default_storage.exists(name))
        for att in kept:
            self.assertTrue(StageAttachment.objects.filter(pk=att.pk).exists())
            self.assertTrue(default_storage.exists(att.file.name))

    def test_delete_ordersheet_removes_only_its_generated_files(self):
        sheet = Ordersheet.objects.create(order=self.order)
        own = self._attach(f"A [ordersheet:{sheet.id}].xlsx", Zone.ORDERSHEET)
        kept = [
            self._attach(f"B [ordersheet:{sheet.id}0].xlsx", Zone.ORDERSHEET),
            self._attach("manual.xlsx", Zone.ORDERSHEET),
            self._attach(f"C [proforma:{sheet.id}].xlsx", Zone.PROFORMA),
        ]
        url = reverse("ordersheet-detail", kwargs={"ordersheet_id": sheet.id})
        self._assertOnlyOwnFilesRemoved(url, own, kept)
        self.assertFalse(Ordersheet.objects.filter(pk=sheet.pk).exists())

    def test_delete_proforma_removes_only_its_generated_files(self):
        pi = ProformaInvoice.objects.create(order=self.order, pi_no="PI-1")
        own = self._attach(f"A [proforma:{pi.id}].xlsx", Zone.PROFORMA)
        kept = [
            self._attach(f"B [proforma:{pi.id}0].xlsx", Zone.PROFORMA),
            self._attach(f"C [ordersheet:{pi.id}].xlsx", Zone.ORDERSHEET),
        ]
        url = reverse("proforma-detail", kwargs={"proforma_id": pi.id})
        self._assertOnlyOwnFilesRemoved(url, own, kept)
        self.assertFalse(ProformaInvoice.objects.filter(pk=pi.pk).exists())

    def _assertNoFileWhenDeletedMidway(self, module, render, generate, obj, pdf_first):
        """pdf_first=False：渲染时被删；True：文件已写入、状态未回写时被删。"""
        real = getattr(module, render)

        def deleteDuringRender(target):
            result = real(target)
            type(obj).objects.filter(pk=obj.pk).delete()
            return result

        def deleteAfterAttach(_att_id):
            type(obj).objects.filter(pk=obj.pk).delete()

        if pdf_first:
            with patch.object(
                module, "enqueue_attachment_pdf_conversion", side_effect=deleteAfterAttach
            ):
                getattr(module, generate)(obj.id, self.admin.id)  # 不抛异常即可
        else:
            with patch.object(module, render, side_effect=deleteDuringRender), patch.object(
                module, "enqueue_attachment_pdf_conversion"
            ) as convert:
                self.assertEqual(getattr(module, generate)(obj.id, self.admin.id), [])
            convert.assert_not_called()
            self.assertFalse(StageAttachment.objects.filter(order=self.order).exists())

    def test_ordersheet_deleted_while_generating(self):
        for pdf_first in (False, True):
            with self.subTest(pdf_first=pdf_first):
                sheet = Ordersheet.objects.create(order=self.order)
                OrdersheetItem.objects.create(ordersheet=sheet, description="A", quantity=1)
                self._assertNoFileWhenDeletedMidway(
                    sheet_builder,
                    "renderOrdersheetWorkbook",
                    "generateAndAttachOrdersheetDocument",
                    sheet,
                    pdf_first,
                )

    def test_proforma_deleted_while_generating(self):
        for pdf_first in (False, True):
            with self.subTest(pdf_first=pdf_first):
                pi = ProformaInvoice.objects.create(order=self.order, pi_no="PI-2")
                ProformaInvoiceItem.objects.create(proforma=pi, model_name="A", quantity=1)
                self._assertNoFileWhenDeletedMidway(
                    pi_builder,
                    "renderProformaWorkbook",
                    "generateAndAttachProformaDocument",
                    pi,
                    pdf_first,
                )
