from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalog.models import Product
from apps.inventory.models import StockItem, StockMovement

User = get_user_model()


class InventorySummaryTests(TestCase):
    """列表附带的页头统计：不随搜索和分页变化。"""

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username="sum-wh", password="pass123", role="warehouse")
        self.client.force_authenticate(user=self.user)
        products = [Product.objects.create(code=f"SUM-{i}", name=f"物料{i}") for i in range(1, 4)]
        StockItem.objects.create(product=products[0], quantity=10)
        StockItem.objects.create(product=products[1], quantity=5)
        StockItem.objects.create(product=products[2], quantity=7, is_deleted=True)
        for movement_type in ("in", "in", "out"):
            self._movement(products[0], movement_type)
        old = self._movement(products[0], "in")
        month_start = timezone.localtime().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        StockMovement.objects.filter(pk=old.pk).update(created_at=month_start - timedelta(seconds=1))

    def _movement(self, product, movement_type):
        return StockMovement.objects.create(
            product=product, movement_type=movement_type, quantity=1,
            reason="测试", balance_after=1, operated_by=self.user,
        )

    def _summary(self, **params):
        response = self.client.get("/api/inventory/items/", params)
        self.assertEqual(response.status_code, 200)
        return response.data["data"]["summary"]

    def test_counts_active_items_and_this_month_movements(self):
        self.assertEqual(
            self._summary(),
            {"item_count": 2, "total_quantity": 15, "month_in": 2, "month_out": 1},
        )

    def test_search_does_not_change_summary(self):
        self.assertEqual(self._summary(search="SUM-2", page_size=1)["item_count"], 2)

    def test_empty_stock_reports_zero(self):
        StockItem.objects.all().delete()
        self.assertEqual(self._summary()["total_quantity"], 0)
