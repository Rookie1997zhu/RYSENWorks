from django.urls import path

from apps.boms.views import (
    BomDetailView,
    BomGenerateDocumentView,
    BomImageUploadView,
    OrderBomListCreateView,
)

urlpatterns = [
    path(
        "orders/<int:order_id>/boms/",
        OrderBomListCreateView.as_view(),
        name="order-boms",
    ),
    path(
        "boms/<int:bom_id>/",
        BomDetailView.as_view(),
        name="bom-detail",
    ),
    path(
        "boms/<int:bom_id>/images/",
        BomImageUploadView.as_view(),
        name="bom-images",
    ),
    path(
        "boms/<int:bom_id>/generate-document/",
        BomGenerateDocumentView.as_view(),
        name="bom-generate-document",
    ),
]
