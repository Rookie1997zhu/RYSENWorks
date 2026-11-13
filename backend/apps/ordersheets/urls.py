from django.urls import path

from apps.ordersheets.views import (
    OrderOrdersheetListCreateView,
    OrdersheetDetailView,
    OrdersheetDocumentDetailView,
    OrdersheetDocumentListView,
    OrdersheetGenerateDocumentView,
    OrdersheetImageUploadView,
    OrdersheetImportDocumentView,
)

urlpatterns = [
    path(
        "orders/<int:order_id>/ordersheets/",
        OrderOrdersheetListCreateView.as_view(),
        name="order-ordersheets",
    ),
    path(
        "orders/<int:order_id>/ordersheet-documents/",
        OrdersheetDocumentListView.as_view(),
        name="ordersheet_documents",
    ),
    path(
        "ordersheet-documents/<int:attachment_id>/",
        OrdersheetDocumentDetailView.as_view(),
        name="ordersheet_document_detail",
    ),
    path(
        "ordersheets/<int:ordersheet_id>/",
        OrdersheetDetailView.as_view(),
        name="ordersheet-detail",
    ),
    path(
        "ordersheets/<int:ordersheet_id>/images/",
        OrdersheetImageUploadView.as_view(),
        name="ordersheet-images",
    ),
    path(
        "ordersheets/<int:ordersheet_id>/generate-document/",
        OrdersheetGenerateDocumentView.as_view(),
        name="ordersheet-generate-document",
    ),
    path(
        "ordersheets/<int:ordersheet_id>/import-document/",
        OrdersheetImportDocumentView.as_view(),
        name="ordersheet-import-document",
    ),
]
