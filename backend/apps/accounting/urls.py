from django.urls import path

from . import views_costs, views_ledger

urlpatterns = [
    path("ledger/", views_ledger.LedgerView.as_view()),
    path("ledger/settle/", views_ledger.LedgerSettleView.as_view()),
    path("ledger/<int:order_id>/", views_ledger.LedgerOrderView.as_view()),
    path("ledger/<int:order_id>/payments/", views_ledger.OrderPaymentsView.as_view()),
    path("ledger/<int:order_id>/shipments/", views_ledger.OrderShipmentsView.as_view()),
    path("payments/<int:pk>/", views_ledger.PaymentDetailView.as_view()),
    path("shipments/<int:pk>/", views_ledger.ShipmentDetailView.as_view()),
    path("sales/<int:year>/<int:month>/", views_costs.SalesView.as_view()),
    path("expenses/", views_costs.ExpenseListView.as_view()),
    path("expenses/<int:pk>/", views_costs.ExpenseDetailView.as_view()),
    path("attachments/", views_costs.AttachmentListView.as_view()),
    path("attachments/<int:pk>/", views_costs.AttachmentDetailView.as_view()),
    path("attachments/<int:pk>/download/", views_costs.AttachmentDownloadView.as_view()),
]
