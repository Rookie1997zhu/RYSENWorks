from django.urls import path

from apps.material_arrivals.views import (
    ArrivalCommitView,
    ArrivalListView,
    ArrivalManualCompleteView,
    ArrivalOrderStatusView,
    ArrivalOrderSummaryView,
    ArrivalPreviewView,
    ArrivalReadView,
    ArrivalRemovedView,
    ArrivalRowDetailView,
    ArrivalTranslationView,
    ArrivalUnmatchedView,
    ArrivalUnreadView,
)

urlpatterns = [
    path("material-arrivals/", ArrivalListView.as_view(), name="arrival_list"),
    path("material-arrivals/<int:pk>/", ArrivalRowDetailView.as_view(), name="arrival_row_detail"),
    path("material-arrivals/orders/", ArrivalOrderSummaryView.as_view(), name="arrival_orders"),
    path("material-arrivals/order-status/", ArrivalOrderStatusView.as_view(), name="arrival_order_status"),
    path("material-arrivals/unmatched/", ArrivalUnmatchedView.as_view(), name="arrival_unmatched"),
    path("material-arrivals/manual-completes/", ArrivalManualCompleteView.as_view(), name="arrival_manual_complete"),
    path("material-arrivals/removed/", ArrivalRemovedView.as_view(), name="arrival_removed"),
    path("material-arrivals/imports/preview/", ArrivalPreviewView.as_view(), name="arrival_preview"),
    path("material-arrivals/imports/", ArrivalCommitView.as_view(), name="arrival_commit"),
    path("material-arrivals/unread/", ArrivalUnreadView.as_view(), name="arrival_unread"),
    path("material-arrivals/read/", ArrivalReadView.as_view(), name="arrival_read"),
    path("material-arrivals/translations/", ArrivalTranslationView.as_view(), name="arrival_translations"),
]
