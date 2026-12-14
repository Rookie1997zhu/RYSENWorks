import json
from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.analytics.models import BehaviorEvent, BehaviorWeeklyReport
from apps.analytics.weekly_report import (
    generateWeeklyReport,
    lastCompletedWeekStart,
    runScheduledWeeklyReport,
)
from apps.audit.models import AuditLog
from apps.catalog.models import Customer
from apps.common.models import SystemSetting
from apps.common.system_settings import aiConfig, reminderConfig
from apps.logistics.models import FreightRate
from apps.orders.models import Order

User = get_user_model()
SECRET = "AIzaSyTESTKEY1234567890abcd"


class ConsoleTestBase(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="admin", password="x", role="admin")
        self.staff = User.objects.create_user(username="staff", password="x", role="purchase")
        self.client.force_authenticate(self.admin)


@override_settings(KIMI_API_KEY="env-key-000000000000", GEMINI_API_KEY="")
class AiSettingTests(ConsoleTestBase):
    def test_env_fallback_and_masked(self):
        res = self.client.get("/api/console/settings/ai/")
        self.assertEqual(res.status_code, 200)
        data = res.data["data"]
        self.assertEqual(data["key_source"], "env")
        self.assertNotIn("api_key", data)
        self.assertEqual(data["api_key_masked"], "env-****0000")

    def test_key_encrypted_masked_and_kept_on_blank(self):
        res = self.client.put("/api/console/settings/ai/", {"api_key": SECRET, "model": "kimi-x"}, format="json")
        self.assertEqual(res.status_code, 200)
        body = json.dumps(res.data)
        self.assertNotIn(SECRET, body)
        self.assertEqual(res.data["data"]["api_key_masked"], "AIza****abcd")
        stored = SystemSetting.objects.get(key="ai").value
        self.assertNotIn(SECRET, json.dumps(stored))
        self.assertEqual(aiConfig()["api_key"], SECRET)

        self.client.put("/api/console/settings/ai/", {"api_key": "", "weekly_report_enabled": True}, format="json")
        config = aiConfig()
        self.assertEqual(config["api_key"], SECRET)
        self.assertTrue(config["weekly_report_enabled"])
        self.assertEqual(config["model"], "kimi-x")

        audit = AuditLog.objects.filter(target_type="system_setting", target_id="ai")
        self.assertTrue(audit.exists())
        self.assertNotIn(SECRET, json.dumps([log.changes for log in audit]))

    def test_clear_key_falls_back_to_env(self):
        self.client.put("/api/console/settings/ai/", {"api_key": SECRET}, format="json")
        self.client.put("/api/console/settings/ai/", {"clear_api_key": True}, format="json")
        self.assertEqual(aiConfig()["key_source"], "env")

    def test_rotated_secret_key_marks_invalid(self):
        self.client.put("/api/console/settings/ai/", {"api_key": SECRET}, format="json")
        with self.settings(SECRET_KEY="rotated-secret"):
            config = aiConfig()
        self.assertTrue(config["key_invalid"])
        self.assertEqual(config["key_source"], "env")

    def test_each_offered_provider_can_be_saved(self):
        # 与 ConsoleSettingsView.vue 下拉项一致
        for provider, model in (("gemini", "gemini-x"), ("kimi", "kimi-x")):
            res = self.client.put(
                "/api/console/settings/ai/", {"provider": provider, "model": model}, format="json"
            )
            self.assertEqual(res.status_code, 200, res.data)
            self.assertEqual(res.data["data"]["provider"], provider)
            self.assertEqual(aiConfig()["provider"], provider)

    def test_unknown_provider_rejected(self):
        res = self.client.put("/api/console/settings/ai/", {"provider": "other"}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_non_admin_forbidden(self):
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.get("/api/console/settings/ai/").status_code, 403)


@override_settings(REMINDER_RUN_AT="09:00", REMINDER_OVERDUE_DAYS=3)
class ReminderSettingTests(ConsoleTestBase):
    def test_db_overrides_env_per_field(self):
        res = self.client.put(
            "/api/console/settings/reminder/",
            {"run_at": "07:30", "delivery_offsets": [1, 7, 3, 7]},
            format="json",
        )
        self.assertEqual(res.status_code, 200)
        config = reminderConfig()
        self.assertEqual(config["run_at"], "07:30")
        self.assertEqual(config["delivery_offsets"], [7, 3, 1])
        self.assertEqual(config["overdue_days"], 3)

    def test_invalid_run_at(self):
        res = self.client.put("/api/console/settings/reminder/", {"run_at": "25:00"}, format="json")
        self.assertEqual(res.status_code, 400)


class FreightAndCompanyTests(ConsoleTestBase):
    def test_company_profile_update_audited(self):
        res = self.client.put(
            "/api/console/settings/company-profile/",
            {"name": "NEW CO", "address": "A", "contact": "B", "phone": "C"},
            format="json",
        )
        self.assertEqual(res.status_code, 200)
        log = AuditLog.objects.get(target_type="companyprofile")
        self.assertEqual(log.changes["name"][1], "NEW CO")

    def test_freight_overlap_rejected(self):
        payload = {
            "payment_type": "collect",
            "weight_from": "0",
            "weight_to": "10",
            "amount": "100",
            "currency": "KRW",
        }
        self.assertEqual(self.client.post("/api/console/settings/freight-rates/", payload, format="json").status_code, 201)
        overlap = {**payload, "weight_from": "5", "weight_to": "20"}
        self.assertEqual(self.client.post("/api/console/settings/freight-rates/", overlap, format="json").status_code, 400)
        rate = FreightRate.objects.get()
        res = self.client.patch(f"/api/console/settings/freight-rates/{rate.id}/", {"amount": "120"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(
            AuditLog.objects.filter(target_type="freightrate", action="update").get().changes, {"amount": ["100.00", "120.00"]}
        )
        self.assertEqual(self.client.delete(f"/api/console/settings/freight-rates/{rate.id}/").status_code, 200)


class BusinessAuditTests(ConsoleTestBase):
    def setUp(self):
        super().setUp()
        customer = Customer.objects.create(name="ACME")
        self.order = Order.objects.create(
            order_no="A-001",
            customer=customer,
            customer_seq=1,
            delivery_date=timezone.localdate() + timedelta(days=30),
            quantity=100,
            created_by=self.admin,
        )

    def test_order_delivery_change_audited(self):
        before = self.order.delivery_date.isoformat()
        after = (self.order.delivery_date + timedelta(days=14)).isoformat()
        res = self.client.patch(
            f"/api/orders/{self.order.id}/",
            {"delivery_date": after, "quantity": 100, "delivery_change_reason": "客户延期"},
            format="json",
        )
        self.assertEqual(res.status_code, 200, res.data)
        log = AuditLog.objects.get(target_type="order")
        self.assertEqual(
            log.changes, {"delivery_date": [before, after], "delivery_change_reason": ["", "客户延期"]}
        )
        self.assertEqual(log.order_id, self.order.id)
        self.assertEqual(log.actor, self.admin)

    def test_noop_update_not_audited(self):
        self.client.patch(f"/api/orders/{self.order.id}/", {"quantity": 100}, format="json")
        self.assertFalse(AuditLog.objects.filter(target_type="order").exists())

    def test_role_change_audited_and_listed(self):
        self.client.patch(f"/api/users/{self.staff.id}/", {"role": "warehouse"}, format="json")
        res = self.client.get("/api/console/audit-logs/", {"target_type": "user"})
        self.assertEqual(res.status_code, 200)
        item = res.data["data"]["items"][0]
        self.assertEqual(item["changes"]["role"], ["purchase", "warehouse"])

    def test_audit_list_admin_only(self):
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.get("/api/console/audit-logs/").status_code, 403)


class WeeklyReportTests(ConsoleTestBase):
    def setUp(self):
        super().setUp()
        self.week_start = lastCompletedWeekStart()
        BehaviorEvent.objects.create(
            user=self.staff,
            event_type=BehaviorEvent.EventType.PAGEVIEW,
            route="/orders",
            created_at=timezone.make_aware(
                timezone.datetime.combine(self.week_start + timedelta(days=1), timezone.datetime.min.time())
            )
            + timedelta(hours=10),
        )

    def test_request_without_key_rejected(self):
        with self.settings(KIMI_API_KEY="", GEMINI_API_KEY=""):
            res = self.client.post("/api/console/ai-reports/", {}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["code"], "AI_NOT_CONFIGURED")

    @override_settings(KIMI_API_KEY="env-key-000000000000")
    def test_request_enqueues_and_generate_uses_aggregates_only(self):
        with mock.patch("apps.analytics.views.enqueueWeeklyReport") as enqueue:
            res = self.client.post("/api/console/ai-reports/", {}, format="json")
        self.assertEqual(res.status_code, 202)
        report_id = res.data["data"]["id"]
        enqueue.assert_called_once_with(report_id)

        with mock.patch("apps.analytics.weekly_report._callModel", return_value="## 周报") as call:
            self.assertEqual(generateWeeklyReport(report_id), "done")
        prompt = call.call_args.args[1]
        self.assertIn('"pageviews": 1', prompt)
        self.assertNotIn("staff", prompt)
        report = BehaviorWeeklyReport.objects.get(pk=report_id)
        self.assertEqual(report.summary, "## 周报")

    @override_settings(KIMI_API_KEY="env-key-000000000000")
    def test_model_failure_marks_failed(self):
        with mock.patch("apps.analytics.views.enqueueWeeklyReport"):
            report_id = self.client.post("/api/console/ai-reports/", {}, format="json").data["data"]["id"]
        with mock.patch("apps.analytics.weekly_report._callModel", side_effect=RuntimeError("quota")):
            self.assertEqual(generateWeeklyReport(report_id), "failed")
        self.assertIn("quota", BehaviorWeeklyReport.objects.get(pk=report_id).error)

    def test_scheduled_skips_when_disabled(self):
        self.assertEqual(runScheduledWeeklyReport(), "skipped: disabled")
