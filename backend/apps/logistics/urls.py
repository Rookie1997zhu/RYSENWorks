from django.urls import path

from apps.logistics.views import (
    ConsoleCompanyProfileView,
    ConsoleFreightRateDetailView,
    ConsoleFreightRateListCreateView,
    FreightRateListView,
    OrderShipmentListCreateView,
    ShipmentCalculateFreightView,
    ShipmentDetailView,
    ShipmentGenerateDocumentsView,
    ShipmentPhotoUploadView,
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
        "logistics/shipments/<int:shipment_id>/photos/",
        ShipmentPhotoUploadView.as_view(),
        name="shipment-photos",
    ),
    path(
        "logistics/freight-rates/",
        FreightRateListView.as_view(),
        name="freight-rates",
    ),
]

console_urlpatterns = [
    path("settings/company-profile/", ConsoleCompanyProfileView.as_view(), name="console_company_profile"),
    path("settings/freight-rates/", ConsoleFreightRateListCreateView.as_view(), name="console_freight_rates"),
    path(
        "settings/freight-rates/<int:rate_id>/",
        ConsoleFreightRateDetailView.as_view(),
        name="console_freight_rate_detail",
    ),
]
