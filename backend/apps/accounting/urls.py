from django.urls import path

from . import views_ledger

urlpatterns = [
    path("ledger/", views_ledger.LedgerView.as_view()),
    path("ledger/settle/", views_ledger.LedgerSettleView.as_view()),
    path("ledger/<int:order_id>/", views_ledger.LedgerOrderView.as_view()),
]
