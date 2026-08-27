from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.inventory.views import StockItemViewSet, StockMovementViewSet

router = DefaultRouter()
router.register("inventory/items", StockItemViewSet, basename="inventory")
router.register("inventory/movements", StockMovementViewSet, basename="inventory_movements")

urlpatterns = [
    path("", include(router.urls)),
]
