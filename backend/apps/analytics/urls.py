from django.urls import path

from apps.analytics.views import (
    AnalyticsApprovalView,
    AnalyticsEventListView,
    AnalyticsOrderStageView,
    AnalyticsOverviewView,
    AnalyticsRankingView,
    AnalyticsUserActivityView,
    BehaviorEventIngestView,
    WeeklyReportListCreateView,
)

urlpatterns = [
    path("analytics/events/", BehaviorEventIngestView.as_view(), name="analytics_events_ingest"),
]

console_urlpatterns = [
    path("analytics/overview/", AnalyticsOverviewView.as_view(), name="console_analytics_overview"),
    path("analytics/rankings/", AnalyticsRankingView.as_view(), name="console_analytics_rankings"),
    path("analytics/order-stages/", AnalyticsOrderStageView.as_view(), name="console_analytics_order_stages"),
    path("analytics/user-activity/", AnalyticsUserActivityView.as_view(), name="console_analytics_user_activity"),
    path("analytics/approvals/", AnalyticsApprovalView.as_view(), name="console_analytics_approvals"),
    path("analytics/events/", AnalyticsEventListView.as_view(), name="console_analytics_events"),
    path("ai-reports/", WeeklyReportListCreateView.as_view(), name="console_ai_reports"),
]
