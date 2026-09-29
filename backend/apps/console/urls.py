from django.urls import path

from apps.accounts.urls import console_urlpatterns as accounts_console_urls
from apps.analytics.urls import console_urlpatterns as analytics_console_urls
from apps.audit.urls import console_urlpatterns as audit_console_urls
from apps.console.role_permission_views import RolePermissionMatrixView
from apps.console.settings_views import AiSettingView, ReminderSettingView
from apps.logistics.urls import console_urlpatterns as logistics_console_urls
from apps.console.export_views import ConsoleExportView
from apps.console.release_views import ReleaseCancelView, ReleaseDetailView, ReleaseListCreateView
from apps.console.storage_views import StorageReportView, StorageScanCreateView
from apps.console.views import (
    MonitorDocumentFailureListView,
    MonitorDocumentRetryView,
    MonitorFailedJobListView,
    MonitorFailedJobRequeueView,
    MonitorHealthView,
    MonitorQueueView,
    MonitorResourcesView,
)

monitor_urlpatterns = [
    path("monitor/health/", MonitorHealthView.as_view(), name="console_monitor_health"),
    path("monitor/resources/", MonitorResourcesView.as_view(), name="console_monitor_resources"),
    path("monitor/queues/", MonitorQueueView.as_view(), name="console_monitor_queues"),
    path("monitor/failed-jobs/", MonitorFailedJobListView.as_view(), name="console_monitor_failed_jobs"),
    path(
        "monitor/failed-jobs/<str:queue_name>/<str:job_id>/requeue/",
        MonitorFailedJobRequeueView.as_view(),
        name="console_monitor_failed_job_requeue",
    ),
    path(
        "monitor/document-failures/",
        MonitorDocumentFailureListView.as_view(),
        name="console_monitor_document_failures",
    ),
    path(
        "monitor/document-failures/<str:kind>/<int:object_id>/retry/",
        MonitorDocumentRetryView.as_view(),
        name="console_monitor_document_retry",
    ),
]

settings_urlpatterns = [
    path("settings/reminder/", ReminderSettingView.as_view(), name="console_settings_reminder"),
    path("settings/ai/", AiSettingView.as_view(), name="console_settings_ai"),
    *logistics_console_urls,
]

urlpatterns = [
    *analytics_console_urls,
    *accounts_console_urls,
    *monitor_urlpatterns,
    *settings_urlpatterns,
    *audit_console_urls,
    path("role-permissions/", RolePermissionMatrixView.as_view(), name="console_role_permissions"),
    path("releases/", ReleaseListCreateView.as_view(), name="console_release_list"),
    path("releases/<int:job_id>/", ReleaseDetailView.as_view(), name="console_release_detail"),
    path("releases/<int:job_id>/cancel/", ReleaseCancelView.as_view(), name="console_release_cancel"),
    path("storage/", StorageReportView.as_view(), name="console_storage"),
    path("storage/scans/", StorageScanCreateView.as_view(), name="console_storage_scan"),
    path("exports/<slug:kind>/", ConsoleExportView.as_view(), name="console_export"),
]
