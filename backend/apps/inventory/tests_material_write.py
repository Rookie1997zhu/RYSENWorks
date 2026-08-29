from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from apps.catalog.models import Product
from apps.inventory.models import StockItem, StockMovement

User = get_user_model()


def _make_image(name="test.png"):
    try:
        from io import BytesIO

        from PIL import Image

        buf = BytesIO()
        Image.new("RGB", (8, 8), color=(20, 80, 120)).save(buf, format="PNG")
        return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")
    except Exception:
        # Fallback tiny valid PNG if Pillow unavailable in unexpected env
        return SimpleUploadedFile(
            name,
            (
                b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
                b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00\x00"
                b"\x00\x04\x00\x01\xa5\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
            ),
            content_type="image/png",
        )


class MaterialWriteTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="admin", password="pass123", role="admin")
        self.warehouse = User.objects.create_user(
            username="warehouse", password="pass123", role="warehouse"
        )
        self.purchase = User.objects.create_user(
            username="purchase", password="pass123", role="purchase"
        )
        product = Product.objects.create(code="MAT-001", name="螺丝")
        self.stock = StockItem.objects.create(
            product=product,
            quantity=10,
            model_no="M1",
            shelf_location="A-01",
            supplier_name="供应商甲",
        )

    def test_post_update_succeeds(self):
        self.client.force_authenticate(user=self.warehouse)
        res = self.client.post(
            f"/api/inventory/items/{self.stock.id}/update/",
            {
                "code": "MAT-001",
                "name": "螺丝改",
                "model_no": "M1-NEW",
                "shelf_location": "A-02",
                "supplier_name": "供应商甲",
            },
            format="multipart",
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["code"], "OK")
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.model_no, "M1-NEW")
        self.assertEqual(self.stock.product.name, "螺丝改")

    def test_create_allows_duplicate_code(self):
        self.client.force_authenticate(user=self.warehouse)
        res = self.client.post(
            "/api/inventory/items/create/",
            {
                "code": "MAT-001",
                "name": "同号料",
                "model_no": "X",
                "quantity": 0,
                "shelf_location": "B-01",
                "supplier_name": "",
                "image": _make_image(),
            },
            format="multipart",
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["code"], "OK")
        self.assertEqual(Product.objects.filter(code="MAT-001").count(), 2)

    def test_purchase_cannot_create(self):
        self.client.force_authenticate(user=self.purchase)
        res = self.client.post(
            "/api/inventory/items/create/",
            {
                "code": "MAT-999",
                "name": "无权",
                "model_no": "X",
                "quantity": 0,
                "shelf_location": "B-01",
                "image": _make_image(),
            },
            format="multipart",
        )
        self.assertEqual(res.status_code, 403)

    def test_soft_delete_writes_out_movement(self):
        self.client.force_authenticate(user=self.warehouse)
        before = StockMovement.objects.count()
        res = self.client.post(
            f"/api/inventory/items/{self.stock.id}/delete/",
            {"reason": "报废清理"},
            format="json",
        )
        self.assertEqual(res.status_code, 200)
        self.stock.refresh_from_db()
        self.assertTrue(self.stock.is_deleted)
        self.assertEqual(self.stock.quantity, 0)
        self.assertEqual(StockMovement.objects.count(), before + 1)
        movement = StockMovement.objects.latest("id")
        self.assertEqual(movement.movement_type, StockMovement.MovementType.OUT)
        self.assertEqual(movement.balance_after, 0)
