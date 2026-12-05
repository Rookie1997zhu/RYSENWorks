from django.urls import path

from apps.boms.views import (
    BomDetailView,
    BomDocumentDetailView,
    BomDocumentListCreateView,
    BomGenerateDocumentView,
    BomImageUploadView,
    BomImportDocumentView,
    OrderBomListCreateView,
)

urlpatterns = [
    path(
        "orders/<int:order_id>/boms/",
        OrderBomListCreateView.as_view(),
        name="order-boms",
    ),
    path(
        "orders/<int:order_id>/boms/import-document/",
        BomImportDocumentView.as_view(),
        name="bom-import-document",
    ),
    path(
        "orders/<int:order_id>/bom-documents/",
        BomDocumentListCreateView.as_view(),
        name="bom_documents",
    ),
    path(
        "bom-documents/<int:attachment_id>/",
        BomDocumentDetailView.as_view(),
        name="bom_document_detail",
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
