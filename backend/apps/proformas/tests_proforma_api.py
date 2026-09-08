from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from apps.catalog.models import Customer, Product
from apps.inventory.models import StockItem
from apps.orders.models import Order, StageAttachment
from apps.proformas.models import ProformaInvoice
from apps.proformas.serializers import deriveLineMetrics, computeSummary

User = get_user_model()


class ProformaCalcTests(TestCase):
    def test_line_metrics_and_zero_real_price(self):
        metrics = deriveLineMetrics("10", "12.5", "10")
        self.assertEqual(metrics["total"], Decimal("125.00000"))
        self.assertEqual(metrics["total_real"], Decimal("100.00000"))
        self.assertEqual(metrics["profit"], Decimal("2.50000"))
        self.assertEqual(metrics["profit_total"], Decimal("25.00000"))
        self.assertEqual(metrics["percentage"], Decimal("0.250000"))

        zero = deriveLineMetrics("3", "9", "0")
        self.assertIsNone(zero["percentage"])
        self.assertEqual(zero["profit"], Decimal("9.00000"))

    def test_summary_percentage_uses_profit_over_total(self):
        customer = Customer.objects.create(name="Calc C")
        admin = User.objects.create_user(username="pi_calc", password="pass", role="admin")
        order = Order.objects.create(
            order_no="99-calc",
            customer=customer,
            customer_seq=1,
            delivery_date=date.today(),
            created_by=admin,
        )
        pi = ProformaInvoice.objects.create(order=order, customer=customer, pi_no="RE-PI-TEST")
        pi.items.create(
            line_no=1,
            quantity=Decimal("10"),
            unit_price=Decimal("12.5"),
            real_price=Decimal("10"),
        )
        pi.items.create(
            line_no=2,
            quantity=Decimal("2"),
            unit_price=Decimal("50"),
            real_price=Decimal("40"),
        )
        summary = computeSummary(pi)
        # totals: 125 + 100 = 225; profit totals: 25 + 20 = 45; 45/225
        self.assertEqual(summary["total"], "225.00")
        self.assertEqual(summary["profit_total"], "45.00")
        self.assertEqual(Decimal(summary["percentage"]), Decimal("0.200000"))


class ProformaApiTests(TestCase):
    def setUp(self):
        self.customer = Customer.objects.create(
            name="客户甲",
            name_en="Customer A",
            contact="Alice",
            phone="13800000000",
            address="中文地址",
            address_en="EN Address Line",
        )
        self.other_customer = Customer.objects.create(
            name="客户乙",
            name_en="Customer B",
            contact="Bob",
            phone="13900000000",
            address_en="Other Addr",
        )
        self.admin = User.objects.create_user(username="pi_admin", password="pass", role="admin")
        self.purchase = User.objects.create_user(
            username="pi_purchase", password="pass", role="purchase"
        )
        self.customer_user = User.objects.create_user(
            username="pi_cust",
            password="pass",
            role="customer",
            customer=self.customer,
        )
        self.order = Order.objects.create(
            order_no="88-pi-01",
            customer=self.customer,
            customer_seq=1,
            delivery_date=date.today(),
            created_by=self.admin,
        )
        product = Product.objects.create(code="PI-P1", name="Lamp")
        self.stock = StockItem.objects.create(
            product=product,
            quantity=100,
            model_no="MDL-1",
            specification="SPEC-A",
        )
        self.client = APIClient()

    def test_create_defaults_snapshot_and_pi_no(self):
        self.client.force_authenticate(self.admin)
        res = self.client.post(f"/api/orders/{self.order.id}/proforma-invoices/", {}, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        data = res.data["data"]
        self.assertTrue(data["pi_no"].startswith("RE-PI-"))
        self.assertEqual(data["customer"], self.customer.id)
        self.assertEqual(data["customer_name"], "Customer A")
        self.assertEqual(data["customer_contact"], "Alice")
        self.assertEqual(data["customer_phone"], "13800000000")
        self.assertEqual(data["customer_address"], "EN Address Line")
        self.assertEqual(data["customer_fax"], "")
        self.assertIn("국제물류", data["logistics_note"])
        self.assertIn("송금방식", data["logistics_note"])

    def test_customer_master_change_does_not_mutate_snapshot(self):
        self.client.force_authenticate(self.admin)
        created = self.client.post(
            f"/api/orders/{self.order.id}/proforma-invoices/",
            {},
            format="json",
        )
        pi_id = created.data["data"]["id"]
        self.customer.name_en = "Changed Name"
        self.customer.save(update_fields=["name_en"])
        detail = self.client.get(f"/api/proforma-invoices/{pi_id}/")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data["data"]["customer_name"], "Customer A")

    def test_save_items_server_derives_metrics(self):
        self.client.force_authenticate(self.admin)
        created = self.client.post(
            f"/api/orders/{self.order.id}/proforma-invoices/",
            {},
            format="json",
        )
        pi_id = created.data["data"]["id"]
        res = self.client.patch(
            f"/api/proforma-invoices/{pi_id}/",
            {
                "customer_fax": "FAX-99",
                "items": [
                    {
                        "stock_item": self.stock.id,
                        "model_name": "MDL-1",
                        "specification": "SPEC-A",
                        "quantity": "10",
                        "unit_price": "12.5",
                        "real_price": "10",
                        "total": "999999",
                        "percentage": "9.9",
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(res.status_code, 200, res.data)
        item = res.data["data"]["items"][0]
        self.assertEqual(item["total"], "125.00000")
        self.assertEqual(item["percentage"], "0.250000")
        self.assertEqual(res.data["data"]["customer_fax"], "FAX-99")
        self.assertEqual(res.data["data"]["summary"]["percentage"], "0.200000")

    def test_deleted_stock_rejected(self):
        self.stock.is_deleted = True
        self.stock.save(update_fields=["is_deleted"])
        self.client.force_authenticate(self.admin)
        created = self.client.post(
            f"/api/orders/{self.order.id}/proforma-invoices/",
            {},
            format="json",
        )
        pi_id = created.data["data"]["id"]
        res = self.client.patch(
            f"/api/proforma-invoices/{pi_id}/",
            {
                "items": [
                    {
                        "stock_item": self.stock.id,
                        "quantity": "1",
                        "unit_price": "1",
                        "real_price": "1",
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(res.status_code, 400)

    def test_customer_role_forbidden(self):
        self.client.force_authenticate(self.customer_user)
        listed = self.client.get(f"/api/orders/{self.order.id}/proforma-invoices/")
        self.assertEqual(listed.status_code, 403)
        created = self.client.post(
            f"/api/orders/{self.order.id}/proforma-invoices/",
            {},
            format="json",
        )
        self.assertEqual(created.status_code, 403)
        docs = self.client.get(f"/api/orders/{self.order.id}/proforma-documents/")
        self.assertEqual(docs.status_code, 403)

    def test_purchase_cannot_write_order_stage(self):
        self.client.force_authenticate(self.purchase)
        created = self.client.post(
            f"/api/orders/{self.order.id}/proforma-invoices/",
            {},
            format="json",
        )
        self.assertEqual(created.status_code, 403)
        # 内部非客户可读
        listed = self.client.get(f"/api/orders/{self.order.id}/proforma-invoices/")
        self.assertEqual(listed.status_code, 200)

    def test_proforma_attachment_hidden_from_generic_stage_list(self):
        self.client.force_authenticate(self.admin)
        att = StageAttachment.objects.create(
            order=self.order,
            stage=Order.Stage.ORDER,
            original_name="secret [proforma:1].xlsx",
            is_image=False,
            display_zone=StageAttachment.DisplayZone.PROFORMA,
            uploaded_by=self.admin,
            file=SimpleUploadedFile(
                "secret.xlsx",
                b"fake",
                content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ),
        )
        panels = self.client.get(f"/api/orders/{self.order.id}/stages/order/attachments/")
        self.assertEqual(panels.status_code, 200)
        ids = [row["id"] for row in panels.data["data"]]
        self.assertNotIn(att.id, ids)

        # 给客户开通订单阶段文件查看时仍不可见
        self.customer_user.role = "customer"
        self.customer_user.save()
        # 若 canViewStageFiles 对客户永远 false，则 403；无论如何不得返回 PI 附件
        self.client.force_authenticate(self.customer_user)
        cust_panels = self.client.get(f"/api/orders/{self.order.id}/stages/order/attachments/")
        if cust_panels.status_code == 200:
            cust_ids = [row["id"] for row in cust_panels.data["data"]]
            self.assertNotIn(att.id, cust_ids)

        self.client.force_authenticate(self.admin)
        docs = self.client.get(f"/api/orders/{self.order.id}/proforma-documents/")
        self.assertEqual(docs.status_code, 200)
        self.assertEqual(len(docs.data["data"]), 1)

    @patch("apps.proformas.views.enqueue_proforma_document_generation")
    def test_generate_requires_items_and_queues(self, enqueue_mock):
        self.client.force_authenticate(self.admin)
        created = self.client.post(
            f"/api/orders/{self.order.id}/proforma-invoices/",
            {},
            format="json",
        )
        pi_id = created.data["data"]["id"]
        empty = self.client.post(f"/api/proforma-invoices/{pi_id}/generate-document/")
        self.assertEqual(empty.status_code, 400)

        self.client.patch(
            f"/api/proforma-invoices/{pi_id}/",
            {
                "items": [
                    {
                        "model_name": "M1",
                        "quantity": "1",
                        "unit_price": "2",
                        "real_price": "1",
                    }
                ]
            },
            format="json",
        )
        queued = self.client.post(f"/api/proforma-invoices/{pi_id}/generate-document/")
        self.assertEqual(queued.status_code, 200, queued.data)
        self.assertEqual(queued.data["data"]["generation_status"], "pending")
        enqueue_mock.assert_called_once()
        pi = ProformaInvoice.objects.get(pk=pi_id)
        self.assertEqual(pi.generation_status, ProformaInvoice.GenerationStatus.PENDING)

    def test_image_upload_and_bind(self):
        from io import BytesIO

        from PIL import Image

        from apps.proformas.models import ProformaImage

        def _png():
            buf = BytesIO()
            Image.new("RGB", (32, 24), color=(20, 80, 120)).save(buf, format="PNG")
            return SimpleUploadedFile("t.png", buf.getvalue(), content_type="image/png")

        self.client.force_authenticate(self.admin)
        created = self.client.post(
            f"/api/orders/{self.order.id}/proforma-invoices/",
            {},
            format="json",
        )
        pi_id = created.data["data"]["id"]
        uploaded = self.client.post(
            f"/api/proforma-invoices/{pi_id}/images/",
            {"file": _png()},
            format="multipart",
        )
        self.assertEqual(uploaded.status_code, 201, uploaded.data)
        image_id = uploaded.data["data"]["id"]
        self.assertTrue(ProformaImage.objects.filter(pk=image_id, proforma_id=pi_id).exists())

        patched = self.client.patch(
            f"/api/proforma-invoices/{pi_id}/",
            {
                "items": [
                    {
                        "model_name": "M1",
                        "quantity": "1",
                        "unit_price": "2",
                        "real_price": "1",
                        "image_id": image_id,
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(patched.status_code, 200, patched.data)
        self.assertEqual(patched.data["data"]["items"][0]["image_id"], image_id)
        self.assertTrue(patched.data["data"]["items"][0]["image_url"])
