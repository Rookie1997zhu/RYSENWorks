from datetime import timedelta
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.test import APIClient

from apps.analytics.models import BehaviorEvent
from apps.approvals.models import ApprovalRequest
from apps.audit.models import AuditLog
from apps.catalog.models import Customer
from apps.console.models import StorageScanReport
from apps.console.storage_scan import summarizeObjects
from apps.orders.models import Order, OrderStageTransition

User = get_user_model()

MEMORY_STORAGE = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}


class ConsoleBatchPermissionTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="batch-admin", password="pass", role="admin")
        self.staff = User.objects.create_user(username="batch-staff", password="pass", role="purchase")

    def test_anonymous_and_staff_are_rejected(self):
        paths = [
            "/api/console/monitor/resources/",
            "/api/console/analytics/order-stages/",
            "/api/console/analytics/user-activity/",
            "/api/console/analytics/approvals/",
            "/api/console/storage/",
            "/api/console/exports/audit-logs/?start_date=2026-01-01&end_date=2026-01-02",
        ]
        for path in paths:
            anonymous = self.client.get(path)
            self.assertEqual(anonymous.status_code, 401, path)
            self.client.force_authenticate(self.staff)
            denied = self.client.get(path)
            self.assertEqual(denied.status_code, 403, path)
            self.client.force_authenticate(None)
        self.client.force_authenticate(self.staff)
        denied_scan = self.client.post("/api/console/storage/scans/")
        self.assertEqual(denied_scan.status_code, 403)
        self.client.force_authenticate(self.admin)
        resources = self.client.get("/api/console/monitor/resources/")
        self.assertEqual(resources.status_code, 200)
        self.assertIn("host", resources.data["data"])
        self.assertIn("agent_online", resources.data["data"])


class OrderStageInsightTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="stage-admin", password="pass", role="admin")
        self.customer = Customer.objects.create(name="Stage Co")
        self.order = Order.objects.create(
            order_no="ST-1",
            name="停留",
            customer=self.customer,
            delivery_date=timezone.localdate() + timedelta(days=10),
            current_stage=Order.Stage.PURCHASE,
            created_by=self.admin,
        )
        now = timezone.now()
        first = OrderStageTransition.objects.create(
            order=self.order,
            from_stage="",
            to_stage=Order.Stage.ORDER,
            kind=OrderStageTransition.Kind.CREATE,
            actor=self.admin,
        )
        second = OrderStageTransition.objects.create(
            order=self.order,
            from_stage=Order.Stage.ORDER,
            to_stage=Order.Stage.PURCHASE,
            kind=OrderStageTransition.Kind.ADVANCE,
            actor=self.admin,
        )
        OrderStageTransition.objects.filter(pk=first.pk).update(created_at=now - timedelta(days=3))
        OrderStageTransition.objects.filter(pk=second.pk).update(created_at=now - timedelta(days=1))
        untouched = Order.objects.create(
            order_no="ST-OLD",
            name="历史",
            customer=self.customer,
            delivery_date=timezone.localdate() + timedelta(days=10),
            current_stage=Order.Stage.WAREHOUSE,
            created_by=self.admin,
        )
        self.untouched = untouched

    def test_completed_stay_ignores_orders_without_transitions(self):
        self.client.force_authenticate(self.admin)
        res = self.client.get("/api/console/analytics/order-stages/", {"days": 30})
        self.assertEqual(res.status_code, 200, res.data)
        stages = {row["stage"]: row for row in res.data["data"]["stages"]}
        self.assertEqual(stages["order"]["count"], 1)
        self.assertEqual(stages["order"]["avg_days"], 2)
        self.assertEqual(stages["purchase"]["count"], 0)
        self.assertEqual(stages["purchase"]["current_count"], 1)
        self.assertEqual(stages["warehouse"]["current_count"], 0)
        longest = res.data["data"]["longest_current"]
        self.assertEqual(longest[0]["order_no"], "ST-1")
        self.assertNotIn(self.untouched.order_no, [row["order_no"] for row in longest])


class UserActivityTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="act-admin", password="pass", role="admin", first_name="管理员")
        self.idle = User.objects.create_user(username="act-idle", password="pass", role="purchase")
        self.customer_user = User.objects.create_user(username="act-customer", password="pass", role="customer")
        BehaviorEvent.objects.create(
            user=self.admin,
            event_type=BehaviorEvent.EventType.PAGEVIEW,
            route="orders",
            client=BehaviorEvent.Client.WEB,
        )

    def test_lists_idle_staff_and_skips_customers(self):
        self.client.force_authenticate(self.admin)
        res = self.client.get("/api/console/analytics/user-activity/", {"days": 7})
        self.assertEqual(res.status_code, 200, res.data)
        items = {row["username"]: row for row in res.data["data"]["items"]}
        self.assertIn("act-idle", items)
        self.assertEqual(items["act-idle"]["active_days"], 0)
        self.assertEqual(items["act-idle"]["pageviews"], 0)
        self.assertIsNone(items["act-idle"]["last_active_at"])
        self.assertEqual(items["act-admin"]["pageviews"], 1)
        self.assertIsNotNone(items["act-admin"]["last_active_at"])
        self.assertNotIn("act-customer", items)


class ApprovalInsightTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="appr-admin", password="pass", role="admin")
        now = timezone.now()
        approved = ApprovalRequest.objects.create(
            form_type=ApprovalRequest.FormType.LEAVE,
            status=ApprovalRequest.Status.APPROVED,
            doc_no="LV-1",
            applicant=self.admin,
            title="休假",
            decided_by=self.admin,
        )
        pending = ApprovalRequest.objects.create(
            form_type=ApprovalRequest.FormType.EXPENSE,
            status=ApprovalRequest.Status.PENDING,
            doc_no="EX-1",
            applicant=self.admin,
            title="费用",
        )
        ApprovalRequest.objects.filter(pk=approved.pk).update(
            created_at=now - timedelta(hours=5),
            decided_at=now - timedelta(hours=1),
        )
        ApprovalRequest.objects.filter(pk=pending.pk).update(created_at=now - timedelta(days=2))

    def test_counts_and_pending(self):
        self.client.force_authenticate(self.admin)
        res = self.client.get("/api/console/analytics/approvals/", {"days": 30})
        self.assertEqual(res.status_code, 200, res.data)
        data = res.data["data"]
        self.assertEqual(data["pending_count"], 1)
        self.assertIsNotNone(data["oldest_pending_at"])
        self.assertEqual(data["avg_decision_seconds"], 4 * 3600)
        pairs = {(row["form_type"], row["status"]): row["count"] for row in data["by_type_status"]}
        self.assertEqual(pairs[("leave", "approved")], 1)
        self.assertEqual(pairs[("expense", "pending")], 1)


class StorageScanTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="store-admin", password="pass", role="admin")
        self.client.force_authenticate(self.admin)

    def test_summarize_marks_old_unreferenced_files_as_orphans(self):
        now = timezone.now()
        summary = summarizeObjects(
            [
                {"key": "stage_files/a.pdf", "size": 100, "modified_at": now - timedelta(days=3)},
                {"key": "stage_files/new.pdf", "size": 50, "modified_at": now - timedelta(hours=1)},
                {"key": "unknown/x.bin", "size": 10, "modified_at": now - timedelta(days=5)},
            ],
            referenced={"stage_files/a.pdf"},
            order_map={"stage_files/a.pdf": "ST-1"},
            now=now,
        )
        self.assertEqual(summary["total_bytes"], 160)
        prefixes = {row["prefix"]: row for row in summary["prefixes"]}
        self.assertEqual(prefixes["stage_files"]["count"], 2)
        self.assertEqual(prefixes["other"]["bytes"], 10)
        self.assertEqual(summary["large_files"][0]["order_no"], "ST-1")
        self.assertEqual(summary["orphans"]["count"], 1)
        self.assertEqual(summary["orphans"]["items"][0]["key"], "unknown/x.bin")

    def test_second_scan_while_running_conflicts(self):
        StorageScanReport.objects.create(status=StorageScanReport.Status.RUNNING, started_at=timezone.now())
        res = self.client.post("/api/console/storage/scans/")
        self.assertEqual(res.status_code, 409)
        self.assertEqual(res.data["code"], "STORAGE_SCAN_IN_PROGRESS")


class ExportTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="export-admin", password="pass", role="admin", first_name="导出员")
        self.client.force_authenticate(self.admin)
        AuditLog.objects.create(
            actor=self.admin,
            actor_name="export-admin",
            action=AuditLog.Action.UPDATE,
            target_type="order",
            target_label="ST-1",
            changes={"name": ["a", "b"]},
        )
        ApprovalRequest.objects.create(
            form_type=ApprovalRequest.FormType.PROPOSAL,
            status=ApprovalRequest.Status.PENDING,
            doc_no="PR-1",
            applicant=self.admin,
            title="禀议",
            amount="12.50",
        )

    def test_audit_export_writes_xlsx_and_audit_row(self):
        today = timezone.localdate().isoformat()
        res = self.client.get(
            "/api/console/exports/audit-logs/",
            {"start_date": today, "end_date": today, "lang": "ko-KR"},
        )
        self.assertEqual(res.status_code, 200, getattr(res, "data", res.content[:200]))
        self.assertIn("spreadsheetml", res["Content-Type"])
        book = load_workbook(BytesIO(res.content))
        rows = list(book.active.iter_rows(values_only=True))
        self.assertEqual(rows[0][0], "시간")
        self.assertEqual(rows[1][2], "수정")
        logged = AuditLog.objects.filter(target_type="export").get()
        self.assertEqual(logged.changes["rows"][1], 1)
        self.assertEqual(logged.changes["kind"][1], "audit-logs")

    def test_too_many_rows(self):
        today = timezone.localdate().isoformat()
        with patch("apps.console.export_views.MAX_EXPORT_ROWS", 0):
            res = self.client.get(
                "/api/console/exports/approvals/",
                {"start_date": today, "end_date": today, "lang": "zh-CN"},
            )
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["code"], "EXPORT_TOO_MANY_ROWS")
        self.assertFalse(AuditLog.objects.filter(target_type="export", target_id="approvals").exists())

    def test_range_over_366_days(self):
        res = self.client.get(
            "/api/console/exports/login-logs/",
            {"start_date": "2024-01-01", "end_date": "2026-01-01"},
        )
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["code"], "EXPORT_RANGE_INVALID")


@override_settings(STORAGES=MEMORY_STORAGE)
class ApprovalAttachmentAuditTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="att-admin", password="pass", role="admin")
        self.approval = ApprovalRequest.objects.create(
            form_type=ApprovalRequest.FormType.INCIDENT,
            status=ApprovalRequest.Status.PENDING,
            doc_no="IN-1",
            applicant=self.admin,
            title="情况",
        )
        self.client.force_authenticate(self.admin)

    def test_upload_and_delete_are_audited(self):
        upload = SimpleUploadedFile("ticket.png", b"\x89PNG\r\n", content_type="image/png")
        created = self.client.post(
            f"/api/approvals/{self.approval.id}/attachments/",
            {"files": upload},
            format="multipart",
        )
        self.assertEqual(created.status_code, 201, getattr(created, "data", None))
        logged = AuditLog.objects.filter(target_type="approval", action=AuditLog.Action.CREATE).get()
        self.assertEqual(logged.changes["attachments"][1], ["ticket.png"])
        attachment_id = created.data["data"]["attachments"][0]["id"]
        deleted = self.client.delete(f"/api/approvals/{self.approval.id}/attachments/{attachment_id}/")
        self.assertEqual(deleted.status_code, 200, getattr(deleted, "data", None))
        removed = AuditLog.objects.filter(target_type="approval", action=AuditLog.Action.DELETE).get()
        self.assertEqual(removed.changes["attachment"][0], "ticket.png")
