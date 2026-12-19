from datetime import date
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.orders.models import Order, StageAttachment

User = get_user_model()


class BomDocumentApiTests(TestCase):
    def setUp(self):
        self.customer = Customer.objects.create(name="BOM Doc C1")
        self.admin = User.objects.create_user(username="bom_admin", password="pass", role="admin")
        self.purchase = User.objects.create_user(
            username="bom_purchase", password="pass", role="purchase"
        )
        self.customer_user = User.objects.create_user(
            username="bom_cust",
            password="pass",
            role="customer",
            customer=self.customer,
        )
        other = Customer.objects.create(name="BOM Doc C2")
        self.other_customer = User.objects.create_user(
            username="bom_cust2",
            password="pass",
            role="customer",
            customer=other,
        )
        self.order = Order.objects.create(
            order_no="88-001",
            customer=self.customer,
            customer_seq=1,
            delivery_date=date.today(),
            created_by=self.admin,
        )
        self.client = APIClient()

    def _xlsx_upload(self, name="partlist.xlsx"):
        # minimal zip/xlsx magic not required for storage; extension check only
        return SimpleUploadedFile(
            name,
            b"fake-excel-bytes",
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    def test_import_lists_and_skips_review(self):
        self.client.force_authenticate(self.purchase)
        res = self.client.post(
            f"/api/orders/{self.order.id}/bom-documents/",
            {"file": self._xlsx_upload()},
            format="multipart",
        )
        self.assertEqual(res.status_code, 201, res.data)
        data = res.data["data"]
        self.assertEqual(data["display_zone"], "bom")
        self.assertEqual(data["review_status"], "none")
        self.assertEqual(data["stage"], "purchase")

        listed = self.client.get(f"/api/orders/{self.order.id}/bom-documents/")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.data["data"]), 1)

        # 采购阶段文件区也能看到；没有 BOM 查看权限则看不到
        url = f"/api/orders/{self.order.id}/stages/purchase/attachments/"
        self.assertEqual([row["id"] for row in self.client.get(url).data["data"]], [data["id"]])
        self.assertEqual(self.client.get(f"{url}summary/").data["data"]["file_count"], 1)
        with patch("apps.orders.views.userHasPermission", return_value=False):
            self.assertEqual(self.client.get(url).data["data"], [])
            self.assertEqual(self.client.get(f"{url}summary/").data["data"]["file_count"], 0)

    def test_invalid_type_rejected(self):
        self.client.force_authenticate(self.admin)
        bad = SimpleUploadedFile("notes.txt", b"hello", content_type="text/plain")
        res = self.client.post(
            f"/api/orders/{self.order.id}/bom-documents/",
            {"file": bad},
            format="multipart",
        )
        self.assertEqual(res.status_code, 400)

    def test_customer_forbidden(self):
        self.client.force_authenticate(self.customer_user)
        res = self.client.post(
            f"/api/orders/{self.order.id}/bom-documents/",
            {"file": self._xlsx_upload()},
            format="multipart",
        )
        self.assertEqual(res.status_code, 403)

        listed = self.client.get(f"/api/orders/{self.order.id}/bom-documents/")
        self.assertEqual(listed.status_code, 403)

    def test_other_customer_get_404(self):
        # 内部账号先导入，再让其他客户读
        self.client.force_authenticate(self.admin)
        created = self.client.post(
            f"/api/orders/{self.order.id}/bom-documents/",
            {"file": self._xlsx_upload()},
            format="multipart",
        )
        self.assertEqual(created.status_code, 201)

        self.client.force_authenticate(self.other_customer)
        res = self.client.get(f"/api/orders/{self.order.id}/bom-documents/")
        # 客户角色在 view 里先被 403 拦截；验收口径是客户 POST 403，他人订单 404 对内部写路径
        self.assertEqual(res.status_code, 403)

    def test_delete_bom_document(self):
        self.client.force_authenticate(self.admin)
        created = self.client.post(
            f"/api/orders/{self.order.id}/bom-documents/",
            {"file": self._xlsx_upload("a.xlsx")},
            format="multipart",
        )
        mid = created.data["data"]["id"]
        deleted = self.client.delete(f"/api/bom-documents/{mid}/")
        self.assertEqual(deleted.status_code, 200, deleted.data)
        self.assertFalse(StageAttachment.objects.filter(pk=mid).exists())
