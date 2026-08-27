from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.catalog.models import Product
from apps.inventory.models import StockItem, StockMovement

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


class StockMovementSearchTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username="warehouse1", password="pass123", role="warehouse")
        self.client.force_authenticate(user=self.user)
        product_a = Product.objects.create(code="MAT-001", name="螺丝")
        product_b = Product.objects.create(code="MAT-002", name="垫片")
        StockItem.objects.create(product=product_a, quantity=10)
        StockItem.objects.create(product=product_b, quantity=5)
        self.movement_a = StockMovement.objects.create(
            product=product_a,
            movement_type=StockMovement.MovementType.IN,
            quantity=10,
            reason="初始入库",
            balance_after=10,
            operated_by=self.user,
        )
        self.movement_b = StockMovement.objects.create(
            product=product_b,
            movement_type=StockMovement.MovementType.OUT,
            quantity=2,
            reason="生产领料",
            balance_after=3,
            operated_by=self.user,
        )

    def test_search_by_product_code(self):
        res = self.client.get("/api/inventory/movements/", {"search": "MAT-001"})
        self.assertEqual(res.status_code, 200)
        ids = [item["id"] for item in res.data["data"]["items"]]
        self.assertEqual(ids, [self.movement_a.id])

    def test_search_by_reason(self):
        res = self.client.get("/api/inventory/movements/", {"search": "领料"})
        self.assertEqual(res.status_code, 200)
        ids = [item["id"] for item in res.data["data"]["items"]]
        self.assertEqual(ids, [self.movement_b.id])

    def test_search_by_operator_username(self):
        res = self.client.get("/api/inventory/movements/", {"search": "warehouse1"})
        self.assertEqual(res.status_code, 200)
        ids = {item["id"] for item in res.data["data"]["items"]}
        self.assertEqual(ids, {self.movement_a.id, self.movement_b.id})

    def test_no_search_returns_all(self):
        res = self.client.get("/api/inventory/movements/")
        self.assertEqual(res.status_code, 200)
        ids = {item["id"] for item in res.data["data"]["items"]}
        self.assertEqual(ids, {self.movement_a.id, self.movement_b.id})


class StockMovementDeleteTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.product = Product.objects.create(code="MAT-001", name="螺丝")
        self.stock = StockItem.objects.create(product=self.product, quantity=10)
        self.warehouse_user = User.objects.create_user(
            username="warehouse1", password="pass123", role="warehouse"
        )
        self.admin_user = User.objects.create_user(username="admin1", password="pass123", role="admin")
        self.purchase_user = User.objects.create_user(
            username="purchase1", password="pass123", role="purchase"
        )
        self.production_user = User.objects.create_user(
            username="production1", password="pass123", role="production"
        )
        self.customer_user = User.objects.create_user(
            username="customer1", password="pass123", role="customer"
        )
        self.movement = StockMovement.objects.create(
            product=self.product,
            movement_type=StockMovement.MovementType.IN,
            quantity=5,
            reason="测试入库",
            balance_after=10,
            operated_by=self.warehouse_user,
        )

    def _delete_as(self, user):
        self.client.force_authenticate(user=user)
        return self.client.delete(f"/api/inventory/movements/{self.movement.id}/")

    def test_warehouse_can_delete_movement(self):
        res = self._delete_as(self.warehouse_user)
        self.assertEqual(res.status_code, 200)
        self.assertFalse(StockMovement.objects.filter(pk=self.movement.id).exists())
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.quantity, 10)

    def test_admin_can_delete_movement(self):
        res = self._delete_as(self.admin_user)
        self.assertEqual(res.status_code, 200)
        self.assertFalse(StockMovement.objects.filter(pk=self.movement.id).exists())

    def test_purchase_cannot_delete_movement(self):
        res = self._delete_as(self.purchase_user)
        self.assertEqual(res.status_code, 403)
        self.assertTrue(StockMovement.objects.filter(pk=self.movement.id).exists())

    def test_production_cannot_delete_movement(self):
        res = self._delete_as(self.production_user)
        self.assertEqual(res.status_code, 403)
        self.assertTrue(StockMovement.objects.filter(pk=self.movement.id).exists())

    def test_customer_cannot_delete_movement(self):
        res = self._delete_as(self.customer_user)
        self.assertEqual(res.status_code, 403)
        self.assertTrue(StockMovement.objects.filter(pk=self.movement.id).exists())
