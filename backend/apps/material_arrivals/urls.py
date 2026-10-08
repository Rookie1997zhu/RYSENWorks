from django.urls import path

from apps.material_arrivals.views import (
    ArrivalCommitView,
    ArrivalListView,
    ArrivalPreviewView,
    ArrivalReadView,
    ArrivalUnreadView,
)

urlpatterns = [
    path("material-arrivals/", ArrivalListView.as_view(), name="arrival_list"),
    path("material-arrivals/imports/preview/", ArrivalPreviewView.as_view(), name="arrival_preview"),
    path("material-arrivals/imports/", ArrivalCommitView.as_view(), name="arrival_commit"),
    path("material-arrivals/unread/", ArrivalUnreadView.as_view(), name="arrival_unread"),
    path("material-arrivals/read/", ArrivalReadView.as_view(), name="arrival_read"),
]
