from django.urls import path

from apps.proformas.views import (
    OrderProformaListCreateView,
    ProformaDetailView,
    ProformaDocumentDetailView,
    ProformaDocumentListView,
    ProformaGenerateDocumentView,
    ProformaImageUploadView,
    ProformaImportDocumentView,
)

urlpatterns = [
    path(
        "orders/<int:order_id>/proforma-invoices/",
        OrderProformaListCreateView.as_view(),
        name="order-proforma-invoices",
    ),
    path(
        "orders/<int:order_id>/proformas/import-document/",
        ProformaImportDocumentView.as_view(),
        name="proforma-import-document",
    ),
    path(
        "orders/<int:order_id>/proforma-documents/",
        ProformaDocumentListView.as_view(),
        name="proforma_documents",
    ),
    path(
        "proforma-documents/<int:attachment_id>/",
        ProformaDocumentDetailView.as_view(),
        name="proforma_document_detail",
    ),
    path(
        "proforma-invoices/<int:proforma_id>/",
        ProformaDetailView.as_view(),
        name="proforma-detail",
    ),
    path(
        "proforma-invoices/<int:proforma_id>/images/",
        ProformaImageUploadView.as_view(),
        name="proforma-images",
    ),
    path(
        "proforma-invoices/<int:proforma_id>/generate-document/",
        ProformaGenerateDocumentView.as_view(),
        name="proforma-generate-document",
    ),
]
