from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.catalog.views import CustomerViewSet, ProductViewSet

router = DefaultRouter()
router.register("customers", CustomerViewSet, basename="customer")
router.register("products", ProductViewSet, basename="product")

urlpatterns = [
    path("", include(router.urls)),
]
