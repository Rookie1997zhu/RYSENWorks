from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.catalog.models import Product
from apps.inventory.models import StockItem

User = get_user_model()


class InventorySearchTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username="viewer", password="pass123", role="warehouse")
        self.client.force_authenticate(user=self.user)
        product_a = Product.objects.create(code="MAT-001", name="螺丝")
        product_b = Product.objects.create(code="MAT-002", name="垫片")
        self.stock_a = StockItem.objects.create(
            product=product_a,
            quantity=10,
            model_no="M1",
            shelf_location="A-01",
            supplier_name="供应商甲",
        )
        self.stock_b = StockItem.objects.create(
            product=product_b,
            quantity=5,
            model_no="M2",
            shelf_location="B-02",
            supplier_name="供应商乙",
        )

    def test_search_by_product_code(self):
        res = self.client.get("/api/inventory/items/", {"search": "MAT-001"})
        self.assertEqual(res.status_code, 200)
        ids = [item["id"] for item in res.data["data"]["items"]]
        self.assertEqual(ids, [self.stock_a.id])

    def test_search_by_shelf_location(self):
        res = self.client.get("/api/inventory/items/", {"search": "B-02"})
        self.assertEqual(res.status_code, 200)
        ids = [item["id"] for item in res.data["data"]["items"]]
        self.assertEqual(ids, [self.stock_b.id])

    def test_no_search_returns_all(self):
        res = self.client.get("/api/inventory/items/")
        self.assertEqual(res.status_code, 200)
        ids = {item["id"] for item in res.data["data"]["items"]}
        self.assertEqual(ids, {self.stock_a.id, self.stock_b.id})

    def test_deleted_item_not_in_results(self):
        self.stock_a.is_deleted = True
        self.stock_a.save(update_fields=["is_deleted"])
        res = self.client.get("/api/inventory/items/", {"search": "MAT-001"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["data"]["items"], [])
