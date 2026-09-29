import json
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.audit.models import AuditLog
from apps.console.models import ReleaseJob
from apps.console.release import HEARTBEAT_KEY, LOG_TAIL_BYTES, agentOnline

User = get_user_model()


class ReleaseApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="release-admin", password="correct-password", role="admin")
        self.staff = User.objects.create_user(username="release-staff", password="x", role="purchase")
        self.client.force_authenticate(self.admin)
        cache.delete(self._throttleKey())
        cache.delete(HEARTBEAT_KEY)

    def tearDown(self):
        cache.delete(self._throttleKey())
        cache.delete(HEARTBEAT_KEY)

    def _throttleKey(self):
        return f"throttle_release_create_{self.admin.pk}"

    def test_non_admin_forbidden(self):
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.get("/api/console/releases/").status_code, 403)
        self.assertEqual(
            self.client.post("/api/console/releases/", {"target": "frontend", "password": "x"}).status_code,
            403,
        )

    def test_anonymous_unauthorized(self):
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get("/api/console/releases/").status_code, 401)

    def test_password_invalid_is_audited_without_password(self):
        secret = "super-secret-pw"
        res = self.client.post("/api/console/releases/", {"target": "frontend", "password": secret}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["code"], "RELEASE_PASSWORD_INVALID")
        log = AuditLog.objects.get(target_type="release_job")
        blob = json.dumps(log.changes)
        self.assertNotIn(secret, blob)
        self.assertEqual(log.changes["result"][1], "password_invalid")

    def test_create_conflict_and_cancel_only_pending(self):
        res = self.client.post(
            "/api/console/releases/",
            {"target": "backend", "password": "correct-password"},
            format="json",
        )
        self.assertEqual(res.status_code, 201)
        job_id = res.data["data"]["id"]
        again = self.client.post(
            "/api/console/releases/",
            {"target": "frontend", "password": "correct-password"},
            format="json",
        )
        self.assertEqual(again.status_code, 409)
        self.assertEqual(again.data["code"], "RELEASE_JOB_IN_PROGRESS")

        cancelled = self.client.post(f"/api/console/releases/{job_id}/cancel/")
        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(cancelled.data["data"]["status"], "cancelled")

        running = ReleaseJob.objects.create(target="frontend", status=ReleaseJob.Status.RUNNING, requested_by=self.admin)
        blocked = self.client.post(f"/api/console/releases/{running.id}/cancel/")
        self.assertEqual(blocked.status_code, 409)
        self.assertEqual(blocked.data["code"], "RELEASE_JOB_NOT_CANCELLABLE")

    def test_create_writes_audit_without_password(self):
        secret = "correct-password"
        res = self.client.post("/api/console/releases/", {"target": "all", "password": secret}, format="json")
        self.assertEqual(res.status_code, 201)
        log = AuditLog.objects.get(target_type="release_job", action=AuditLog.Action.CREATE)
        self.assertNotIn(secret, json.dumps(log.changes))
        self.assertEqual(log.changes["target"][1], "all")

    def test_rate_limit(self):
        for _ in range(5):
            res = self.client.post("/api/console/releases/", {"target": "frontend", "password": "nope"}, format="json")
            self.assertEqual(res.status_code, 400, res.data)
        limited = self.client.post("/api/console/releases/", {"target": "frontend", "password": "nope"}, format="json")
        self.assertEqual(limited.status_code, 429)
        self.assertEqual(limited.data["code"], "RELEASE_RATE_LIMITED")

    def test_list_reports_agent_offline_until_heartbeat(self):
        res = self.client.get("/api/console/releases/")
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.data["data"]["agent_online"])
        self.assertEqual(res.data["data"]["items"], [])


class ReleaseCommandTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="release-cmd", password="x", role="admin")
        cache.delete(HEARTBEAT_KEY)

    def tearDown(self):
        cache.delete(HEARTBEAT_KEY)

    def test_claim_empty_then_oldest_pending(self):
        out = StringIO()
        call_command("release_agent_claim", stdout=out)
        self.assertEqual(out.getvalue().strip(), "")
        self.assertTrue(agentOnline())

        older = ReleaseJob.objects.create(target="frontend", requested_by=self.admin)
        newer = ReleaseJob.objects.create(target="backend", requested_by=self.admin)
        ReleaseJob.objects.filter(pk=older.pk).update(created_at=timezone.now() - timedelta(minutes=5))

        first = StringIO()
        call_command("release_agent_claim", stdout=first)
        payload = json.loads(first.getvalue())
        self.assertEqual(payload, {"id": older.id, "target": "frontend"})
        older.refresh_from_db()
        self.assertEqual(older.status, ReleaseJob.Status.RUNNING)
        newer.refresh_from_db()
        self.assertEqual(newer.status, ReleaseJob.Status.PENDING)

    def test_stale_running_job_is_failed(self):
        stale = ReleaseJob.objects.create(
            target="backend",
            status=ReleaseJob.Status.RUNNING,
            requested_by=self.admin,
            started_at=timezone.now() - timedelta(minutes=61),
        )
        out = StringIO()
        call_command("release_agent_claim", stdout=out)
        self.assertEqual(out.getvalue().strip(), "")
        stale.refresh_from_db()
        self.assertEqual(stale.status, ReleaseJob.Status.FAILED)
        self.assertEqual(stale.error_code, "RELEASE_JOB_STALE")

    def test_report_appends_and_truncates_log(self):
        job = ReleaseJob.objects.create(target="frontend", status=ReleaseJob.Status.RUNNING, requested_by=self.admin)
        with mock.patch("sys.stdin", StringIO("abc")):
            call_command("release_agent_report", f"--job={job.id}", "--status=running")
        with mock.patch("sys.stdin", StringIO("def")):
            call_command(
                "release_agent_report",
                f"--job={job.id}",
                "--status=succeeded",
                "--migrations=console.0001_releasejob,console.0002_next",
                "--backup-file=backups/pre-release-1.dump",
            )
        job.refresh_from_db()
        self.assertEqual(job.log, "abcdef")
        self.assertEqual(job.status, ReleaseJob.Status.SUCCEEDED)
        self.assertEqual(job.migrations_applied, ["console.0001_releasejob", "console.0002_next"])
        self.assertEqual(job.backup_file, "backups/pre-release-1.dump")
        self.assertIsNotNone(job.finished_at)

        huge = "x" * (LOG_TAIL_BYTES + 4096)
        with mock.patch("sys.stdin", StringIO(huge)):
            call_command("release_agent_report", f"--job={job.id}", "--status=failed")
        job.refresh_from_db()
        self.assertLessEqual(len(job.log.encode("utf-8")), LOG_TAIL_BYTES)
        self.assertTrue(job.log.endswith("x"))
        self.assertEqual(job.status, ReleaseJob.Status.SUCCEEDED)

    def test_report_missing_job(self):
        with self.assertRaises(CommandError):
            with mock.patch("sys.stdin", StringIO("")):
                call_command("release_agent_report", "--job=999999", "--status=failed")
