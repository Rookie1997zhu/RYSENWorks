from django.urls import path

from . import views_ledger

urlpatterns = [
    path("ledger/", views_ledger.LedgerView.as_view()),
    path("ledger/settle/", views_ledger.LedgerSettleView.as_view()),
    path("ledger/<int:order_id>/", views_ledger.LedgerOrderView.as_view()),
    path("ledger/<int:order_id>/payments/", views_ledger.OrderPaymentsView.as_view()),
    path("ledger/<int:order_id>/shipments/", views_ledger.OrderShipmentsView.as_view()),
    path("payments/<int:pk>/", views_ledger.PaymentDetailView.as_view()),
    path("shipments/<int:pk>/", views_ledger.ShipmentDetailView.as_view()),
]
