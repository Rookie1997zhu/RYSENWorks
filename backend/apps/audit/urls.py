from django.urls import path

from apps.audit.views import AuditLogListView

console_urlpatterns = [
    path("audit-logs/", AuditLogListView.as_view(), name="console_audit_logs"),
]
