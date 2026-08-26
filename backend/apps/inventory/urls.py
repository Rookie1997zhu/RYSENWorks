from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.inventory.views import StockItemViewSet, StockMovementListView

router = DefaultRouter()
router.register("inventory/items", StockItemViewSet, basename="inventory")

urlpatterns = [
    path("inventory/movements/", StockMovementListView.as_view(), name="inventory_movements"),
    path("", include(router.urls)),
]
