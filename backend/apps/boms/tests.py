from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.boms.models import Bom, BomImage, BomItem
from apps.catalog.models import Customer, Product
from apps.inventory.models import StockItem
from apps.orders.models import Order, StageAttachment

User = get_user_model()


def _png(name="t.png", size=(32, 24)):
    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", size, color=(20, 80, 120)).save(buf, format="PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


class BomApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(
            username="bom_admin", password="pass12345", role="admin"
        )
        self.purchase = User.objects.create_user(
            username="bom_purchase", password="pass12345", role="purchase"
        )
        self.warehouse = User.objects.create_user(
            username="bom_wh", password="pass12345", role="warehouse"
        )
        self.customer_user = User.objects.create_user(
            username="bom_cust", password="pass12345", role="customer"
        )
        self.customer = Customer.objects.create(name="BOM Cust")
        self.product = Product.objects.create(code="BOM-P1", name="Resistor")
        self.stock = StockItem.objects.create(
            product=self.product, model_no="10K", supplier_name="VendorA", quantity=100
        )
        self.order = Order.objects.create(
            order_no="BOM-ORD-001",
            name="Tooth Case",
            customer=self.customer,
            created_by=self.admin,
            delivery_date=timezone.localdate(),
            current_stage=Order.Stage.PURCHASE,
        )

    def test_purchase_can_create_draft_with_items(self):
        self.client.force_authenticate(user=self.purchase)
        res = self.client.post(
            f"/api/orders/{self.order.id}/boms/",
            {
                "title": "Test BOM",
                "status": "draft",
                "sale_price": "25.938",
                "plan_quantity": 11000,
                "exchange_rate": "170",
                "items": [
                    {"row_type": "group", "seq_no": "1", "part_name": "Packing"},
                    {
                        "row_type": "item",
                        "seq_no": "1",
                        "part_name": "SCREW",
                        "description": "1.7*6",
                        "quantity": "2",
                        "unit_price": "0.0045",
                        "stock_item": self.stock.id,
                        "vendor_name": "欧力螺丝",
                    },
                ],
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.content)
        data = res.data["data"]
        self.assertEqual(data["status"], "draft")
        self.assertEqual(len(data["items"]), 2)
        item = next(i for i in data["items"] if i["row_type"] == "item")
        self.assertEqual(item["amount"], "0.009000")
        self.assertEqual(data["summary"]["mc"], "0.00900")
        self.assertEqual(Bom.objects.filter(order=self.order).count(), 1)

    def test_item_sync_add_update_delete(self):
        self.client.force_authenticate(user=self.admin)
        bom = Bom.objects.create(order=self.order, title="Sync", created_by=self.admin)
        keep = BomItem.objects.create(
            bom=bom,
            line_no=1,
            part_name="Keep",
            quantity=Decimal("1"),
            unit_price=Decimal("1"),
            amount=Decimal("1"),
        )
        remove = BomItem.objects.create(
            bom=bom, line_no=2, part_name="Remove", quantity=1, unit_price=1, amount=1
        )
        res = self.client.patch(
            f"/api/boms/{bom.id}/",
            {
                "items": [
                    {
                        "id": keep.id,
                        "row_type": "item",
                        "part_name": "KeepUpdated",
                        "quantity": "3",
                        "unit_price": "2",
                    },
                    {
                        "row_type": "item",
                        "part_name": "New",
                        "quantity": "1",
                        "unit_price": "5",
                    },
                ]
            },
            format="json",
        )
        self.assertEqual(res.status_code, 200, res.content)
        keep.refresh_from_db()
        self.assertEqual(keep.part_name, "KeepUpdated")
        self.assertEqual(keep.amount, Decimal("6.00000"))
        self.assertFalse(BomItem.objects.filter(pk=remove.pk).exists())
        self.assertEqual(bom.items.count(), 2)

    def test_customer_cannot_read_or_write(self):
        self.client.force_authenticate(user=self.customer_user)
        res = self.client.get(f"/api/orders/{self.order.id}/boms/")
        self.assertEqual(res.status_code, 403)
        res = self.client.post(
            f"/api/orders/{self.order.id}/boms/", {"title": "x"}, format="json"
        )
        self.assertEqual(res.status_code, 403)

    def test_warehouse_cannot_write_purchase_bom(self):
        self.client.force_authenticate(user=self.warehouse)
        res = self.client.get(f"/api/orders/{self.order.id}/boms/")
        self.assertEqual(res.status_code, 200)
        res = self.client.post(
            f"/api/orders/{self.order.id}/boms/", {"title": "x"}, format="json"
        )
        self.assertEqual(res.status_code, 403)

    @override_settings(
        STORAGES={
            "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
            "staticfiles": {
                "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
            },
        }
    )
    def test_image_upload_and_orphan_gc(self):
        self.client.force_authenticate(user=self.purchase)
        bom = Bom.objects.create(order=self.order, title="Img", created_by=self.purchase)
        res = self.client.post(
            f"/api/boms/{bom.id}/images/",
            {"file": _png()},
            format="multipart",
        )
        self.assertEqual(res.status_code, 201, res.content)
        image_id = res.data["data"]["id"]
        self.assertTrue(BomImage.objects.filter(pk=image_id).exists())

        # attach to item
        res = self.client.patch(
            f"/api/boms/{bom.id}/",
            {
                "items": [
                    {
                        "row_type": "item",
                        "part_name": "WithImg",
                        "quantity": "1",
                        "unit_price": "1",
                        "image_id": image_id,
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(res.data["data"]["items"][0]["image_id"], image_id)

        # remove image reference -> orphan GC
        res = self.client.patch(
            f"/api/boms/{bom.id}/",
            {
                "items": [
                    {
                        "id": res.data["data"]["items"][0]["id"],
                        "row_type": "item",
                        "part_name": "WithImg",
                        "quantity": "1",
                        "unit_price": "1",
                        "image_id": None,
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(res.status_code, 200, res.content)
        self.assertFalse(BomImage.objects.filter(pk=image_id).exists())

    @override_settings(
        STORAGES={
            "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
            "staticfiles": {
                "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
            },
        }
    )
    def test_cross_bom_image_rejected(self):
        self.client.force_authenticate(user=self.admin)
        bom_a = Bom.objects.create(order=self.order, title="A", created_by=self.admin)
        bom_b = Bom.objects.create(order=self.order, title="B", created_by=self.admin)
        res = self.client.post(
            f"/api/boms/{bom_a.id}/images/", {"file": _png()}, format="multipart"
        )
        image_id = res.data["data"]["id"]
        res = self.client.patch(
            f"/api/boms/{bom_b.id}/",
            {
                "items": [
                    {
                        "row_type": "item",
                        "part_name": "Steal",
                        "quantity": "1",
                        "unit_price": "1",
                        "image_id": image_id,
                    }
                ]
            },
            format="json",
        )
        self.assertEqual(res.status_code, 400)

    @override_settings(
        STORAGES={
            "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
            "staticfiles": {
                "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
            },
        }
    )
    @patch("apps.boms.views.enqueue_bom_document_generation")
    def test_generate_document_queues(self, mock_enqueue):
        self.client.force_authenticate(user=self.purchase)
        bom = Bom.objects.create(order=self.order, title="Gen", created_by=self.purchase)
        BomItem.objects.create(
            bom=bom,
            line_no=1,
            part_name="PCB",
            quantity=Decimal("1"),
            unit_price=Decimal("0.5"),
            amount=Decimal("0.5"),
        )
        res = self.client.post(f"/api/boms/{bom.id}/generate-document/")
        self.assertEqual(res.status_code, 200, res.content)
        bom.refresh_from_db()
        self.assertEqual(bom.generation_status, Bom.GenerationStatus.PENDING)
        mock_enqueue.assert_called_once()

    def test_generate_without_items_rejected(self):
        self.client.force_authenticate(user=self.admin)
        bom = Bom.objects.create(order=self.order, title="Empty", created_by=self.admin)
        res = self.client.post(f"/api/boms/{bom.id}/generate-document/")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["code"], "BOM_NO_ITEMS")


class BomDocumentBuilderTests(TestCase):
    @override_settings(
        STORAGES={
            "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
            "staticfiles": {
                "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
            },
        }
    )
    @patch("apps.boms.document_builder.enqueue_attachment_pdf_conversion")
    def test_render_and_attach(self, mock_pdf):
        admin = User.objects.create_user(
            username="bom_doc", password="pass12345", role="admin"
        )
        customer = Customer.objects.create(name="Doc Cust")
        order = Order.objects.create(
            order_no="BOM-DOC-1",
            name="Case",
            customer=customer,
            created_by=admin,
            delivery_date=timezone.localdate(),
        )
        bom = Bom.objects.create(
            order=order,
            title="SELFME Part List",
            version="V 1.0P",
            sale_price=Decimal("25.938"),
            plan_quantity=11000,
            exchange_rate=Decimal("170"),
            created_by=admin,
        )
        BomItem.objects.create(
            bom=bom, line_no=1, row_type="group", seq_no="1", part_name="Packing"
        )
        BomItem.objects.create(
            bom=bom,
            line_no=2,
            row_type="item",
            seq_no="1",
            part_name="SCREW",
            description="FA 1.7*6",
            quantity=Decimal("2"),
            unit_price=Decimal("0.0045"),
            amount=Decimal("0.009"),
            vendor_name="欧力",
        )
        from apps.boms.document_builder import generateAndAttachBomDocument

        ids = generateAndAttachBomDocument(bom.id, admin.id)
        self.assertEqual(len(ids), 1)
        bom.refresh_from_db()
        self.assertEqual(bom.generation_status, Bom.GenerationStatus.DONE)
        att = StageAttachment.objects.get(pk=ids[0])
        self.assertEqual(att.stage, Order.Stage.PURCHASE)
        self.assertIn(f"[bom:{bom.id}]", att.original_name)
        mock_pdf.assert_called()

        again = generateAndAttachBomDocument(bom.id, admin.id)
        self.assertEqual(len(again), 1)
        self.assertNotEqual(again[0], ids[0])
        kept = StageAttachment.objects.filter(
            order=order,
            display_zone=StageAttachment.DisplayZone.BOM,
        )
        self.assertEqual(kept.count(), 2)
