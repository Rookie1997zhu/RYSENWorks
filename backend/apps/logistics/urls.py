from django.urls import path

from apps.logistics.views import (
    FreightRateListView,
    OrderShipmentListCreateView,
    ShipmentCalculateFreightView,
    ShipmentDetailView,
    ShipmentGenerateDocumentsView,
)

urlpatterns = [
    path(
        "orders/<int:order_id>/shipments/",
        OrderShipmentListCreateView.as_view(),
        name="order-shipments",
    ),
    path(
        "logistics/shipments/<int:shipment_id>/",
        ShipmentDetailView.as_view(),
        name="shipment-detail",
    ),
    path(
        "logistics/shipments/<int:shipment_id>/calculate-freight/",
        ShipmentCalculateFreightView.as_view(),
        name="shipment-calculate-freight",
    ),
    path(
        "logistics/shipments/<int:shipment_id>/generate-documents/",
        ShipmentGenerateDocumentsView.as_view(),
        name="shipment-generate-documents",
    ),
    path(
        "logistics/freight-rates/",
        FreightRateListView.as_view(),
        name="freight-rates",
    ),
]
