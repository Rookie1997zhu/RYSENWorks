from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.orders.models import Order, StageAttachment, StageFolder

User = get_user_model()


class OrderDuplicateApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(
            username="dup_admin", password="pass123", role="admin"
        )
        self.purchase = User.objects.create_user(
            username="dup_buy", password="pass123", role="purchase"
        )
        self.customer = Customer.objects.create(name="DupCo", name_en="DupCo")
        self.other_customer = Customer.objects.create(name="OtherCo", name_en="OtherCo")
        self.source = Order.objects.create(
            order_no="DUP-SRC-1",
            name="源单",
            customer=self.customer,
            requirement="旧要求",
            delivery_date=timezone.localdate(),
            current_stage=Order.Stage.PURCHASE,
            created_by=self.admin,
            remark="备注保留",
            image_html="<p>cover</p>",
        )
        root = StageFolder.objects.create(
            order=self.source,
            stage=Order.Stage.PURCHASE,
            name="采购资料",
            created_by=self.admin,
        )
        child = StageFolder.objects.create(
            order=self.source,
            stage=Order.Stage.PURCHASE,
            name="子目录",
            parent=root,
            created_by=self.admin,
        )
        StageAttachment.objects.create(
            order=self.source,
            stage=Order.Stage.PURCHASE,
            folder=child,
            file=SimpleUploadedFile("a.txt", b"hello-a", content_type="text/plain"),
            original_name="a.txt",
            is_image=False,
            display_zone=StageAttachment.DisplayZone.PANEL,
            conversion_status=StageAttachment.ConversionStatus.NOT_REQUIRED,
            review_status=StageAttachment.ReviewStatus.APPROVED,
            uploaded_by=self.admin,
        )
        StageAttachment.objects.create(
            order=self.source,
            stage=Order.Stage.ORDER,
            folder=None,
            file=SimpleUploadedFile("b.txt", b"hello-b", content_type="text/plain"),
            original_name="b.txt",
            is_image=False,
            display_zone=StageAttachment.DisplayZone.PANEL,
            conversion_status=StageAttachment.ConversionStatus.NOT_REQUIRED,
            review_status=StageAttachment.ReviewStatus.NONE,
            uploaded_by=self.admin,
        )
        self.client.force_authenticate(self.admin)

    def _payload(self, **overrides):
        data = {
            "customer": self.customer.id,
            "order_no": "DUP-NEW-1",
            "name": "返单名",
            "delivery_date": timezone.localdate().isoformat(),
            "requirement": "新要求",
            "end_customer": None,
        }
        data.update(overrides)
        return data

    def test_duplicate_copies_files_and_resets_stage(self):
        res = self.client.post(
            f"/api/orders/{self.source.id}/duplicate/",
            self._payload(),
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        new_id = res.data["data"]["id"]
        new_order = Order.objects.get(pk=new_id)
        self.assertEqual(new_order.order_no, "DUP-NEW-1")
        self.assertEqual(new_order.name, "返单名")
        self.assertEqual(new_order.requirement, "新要求")
        self.assertEqual(new_order.current_stage, Order.Stage.ORDER)
        self.assertEqual(new_order.remark, "备注保留")
        self.assertEqual(new_order.image_html, "<p>cover</p>")
        self.assertEqual(StageFolder.objects.filter(order=new_order).count(), 2)
        atts = list(StageAttachment.objects.filter(order=new_order).order_by("original_name"))
        self.assertEqual(len(atts), 2)
        names = {a.original_name for a in atts}
        self.assertEqual(names, {"a.txt", "b.txt"})
        purchase_att = next(a for a in atts if a.original_name == "a.txt")
        self.assertEqual(purchase_att.review_status, StageAttachment.ReviewStatus.PENDING)
        self.assertIsNone(purchase_att.reviewed_by)
        self.assertTrue(purchase_att.folder_id)
        self.assertNotEqual(purchase_att.file.name, "")
        # Independent bytes
        with purchase_att.file.open("rb") as fh:
            self.assertEqual(fh.read(), b"hello-a")
        # Source stage unchanged
        self.source.refresh_from_db()
        self.assertEqual(self.source.current_stage, Order.Stage.PURCHASE)

    def test_stage_attachments_summary_includes_bom_files(self):
        StageAttachment.objects.create(
            order=self.source,
            stage=Order.Stage.PURCHASE,
            folder=None,
            file=SimpleUploadedFile("zone-bom.txt", b"bom", content_type="text/plain"),
            original_name="zone-bom.txt",
            is_image=False,
            display_zone=StageAttachment.DisplayZone.BOM,
            conversion_status=StageAttachment.ConversionStatus.NOT_REQUIRED,
            review_status=StageAttachment.ReviewStatus.NONE,
            uploaded_by=self.admin,
        )
        res = self.client.get(f"/api/orders/{self.source.id}/stages/purchase/attachments/summary/")
        self.assertEqual(res.status_code, 200, res.data)
        data = res.data["data"]
        self.assertEqual(data["file_count"], 2)
        self.assertEqual(data["folder_count"], 2)
        self.assertEqual(data["pending_review_count"], 0)
        listing = self.client.get(f"/api/orders/{self.source.id}/stages/purchase/attachments/")
        self.assertEqual(listing.status_code, 200, listing.data)
        for row in listing.data["data"]:
            self.assertEqual(row.get("preview_pdf_url") or "", "")

    def test_duplicate_order_no_conflict(self):
        res = self.client.post(
            f"/api/orders/{self.source.id}/duplicate/",
            self._payload(order_no="DUP-SRC-1"),
            format="json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["code"], "VALIDATION_ERROR")

    def test_duplicate_requires_order_no(self):
        res = self.client.post(
            f"/api/orders/{self.source.id}/duplicate/",
            self._payload(order_no=""),
            format="json",
        )
        self.assertEqual(res.status_code, 400)

    def test_customer_role_forbidden(self):
        cust_user = User.objects.create_user(
            username="dup_cust",
            password="pass123",
            role="customer",
            customer=self.customer,
        )
        self.client.force_authenticate(cust_user)
        res = self.client.post(
            f"/api/orders/{self.source.id}/duplicate/",
            self._payload(order_no="DUP-CUST-1"),
            format="json",
        )
        self.assertEqual(res.status_code, 403)
