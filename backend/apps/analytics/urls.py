from django.urls import path

from apps.analytics.views import (
    AnalyticsEventListView,
    AnalyticsOverviewView,
    AnalyticsRankingView,
    BehaviorEventIngestView,
    WeeklyReportListCreateView,
)

urlpatterns = [
    path("analytics/events/", BehaviorEventIngestView.as_view(), name="analytics_events_ingest"),
]

console_urlpatterns = [
    path("analytics/overview/", AnalyticsOverviewView.as_view(), name="console_analytics_overview"),
    path("analytics/rankings/", AnalyticsRankingView.as_view(), name="console_analytics_rankings"),
    path("analytics/events/", AnalyticsEventListView.as_view(), name="console_analytics_events"),
    path("ai-reports/", WeeklyReportListCreateView.as_view(), name="console_ai_reports"),
]
