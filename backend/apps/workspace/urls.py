from django.urls import path

from apps.workspace.views import (
    WorkspaceExchangeRateView,
    WorkspaceWeatherHistoryView,
    WorkspaceStaffStatusDetailView,
    WorkspaceStaffStatusListView,
    WorkspaceWeatherView,
)

urlpatterns = [
    path("workspace/weather/", WorkspaceWeatherView.as_view(), name="workspace_weather"),
    path("workspace/weather/history/", WorkspaceWeatherHistoryView.as_view(), name="workspace_weather_history"),
    path("workspace/exchange-rate/", WorkspaceExchangeRateView.as_view(), name="workspace_exchange_rate"),
    path(
        "workspace/staff-status/",
        WorkspaceStaffStatusListView.as_view(),
        name="workspace_staff_status_list",
    ),
    path(
        "workspace/staff-status/<int:user_id>/",
        WorkspaceStaffStatusDetailView.as_view(),
        name="workspace_staff_status_detail",
    ),
]
