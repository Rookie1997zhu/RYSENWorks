from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.approvals.models import ApprovalRequest
from apps.approvals.services import countLeaveDays, eligibleDate, translatableFields
from apps.calendar_events.models import CalendarHoliday
from apps.common.gemini_translate import GeminiNotConfiguredError

User = get_user_model()

MEMORY_STORAGE = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}


def leave_body(**overrides):
    body = {
        "form_type": "leave",
        "title": "",
        "start_date": "2026-03-02",
        "end_date": "2026-03-02",
        "start_half": "am",
        "end_half": "pm",
        "content": {
            "leave_category": "annual",
            "reason": "家中有事",
            "handover": "张三",
            "emergency_phone": "13800000000",
        },
    }
    body.update(overrides)
    return body


class LeaveQuotaTests(TestCase):
    def test_eligible_date_and_feb29(self):
        self.assertEqual(eligibleDate(date(2024, 3, 1)), date(2025, 3, 2))
        self.assertEqual(eligibleDate(date(2024, 2, 29)), date(2025, 3, 1))
        self.assertIsNone(eligibleDate(None))

    def test_calendar_days_include_weekend_and_holiday(self):
        # Mon 2 through Sat 7 is 6 natural days, including Wed off and Sat.
        days = countLeaveDays(date(2026, 3, 2), date(2026, 3, 7), "am", "pm")
        self.assertEqual(days, Decimal("6"))
        half = countLeaveDays(date(2026, 3, 2), date(2026, 3, 2), "pm", "pm")
        self.assertEqual(half, Decimal("0.5"))

    def test_translatable_fields_skip_choices_dates_and_default_titles(self):
        expense = ApprovalRequest(
            form_type=ApprovalRequest.FormType.EXPENSE,
            title="费用支出审批单",
            content={
                "payee": "供应商",
                "reason": "买纸",
                "expense_date": "2026-09-28",
                "category": "office",
                "items": [{"name": "纸", "remark": "A4", "quantity": "1", "unit_price": "36"}],
            },
            decision_comment="同意",
        )
        self.assertEqual(
            set(translatableFields(expense)),
            {
                "content.payee",
                "content.reason",
                "content.items.0.name",
                "content.items.0.remark",
                "decision_comment",
            },
        )
        proposal = ApprovalRequest(
            form_type=ApprovalRequest.FormType.PROPOSAL,
            title="更换空压机",
            content={
                "category": "equipment",
                "background": "老化",
                "purpose": "稳产",
                "plan": "采购",
                "expected_effect": "少停机",
                "risk": "",
                "execute_date": "2026-10-01",
                "items": [{"name": "空压机", "remark": ""}],
            },
        )
        proposal_fields = translatableFields(proposal)
        self.assertIn("title", proposal_fields)
        self.assertNotIn("content.risk", proposal_fields)
        self.assertNotIn("content.execute_date", proposal_fields)
        self.assertIn("content.items.0.name", proposal_fields)


@override_settings(STORAGES=MEMORY_STORAGE)
class ApprovalApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="admin", password="pass123", role="admin")
        self.staff = User.objects.create_user(
            username="staff",
            password="pass123",
            role="purchase",
            hire_date=date(2024, 3, 1),
        )
        self.other = User.objects.create_user(
            username="other",
            password="pass123",
            role="warehouse",
            hire_date=date(2020, 1, 1),
        )
        self.newbie = User.objects.create_user(
            username="newbie",
            password="pass123",
            role="production",
            hire_date=date(2026, 1, 5),
        )
        self.customer = User.objects.create_user(username="cust", password="pass123", role="customer")

    def _auth(self, user):
        self.client.force_authenticate(user=user)

    def _create_leave(self, user, **overrides):
        self._auth(user)
        return self.client.post("/api/approvals/", leave_body(**overrides), format="json")

    def test_not_eligible_before_one_year(self):
        res = self._create_leave(self.newbie, start_date="2026-03-02", end_date="2026-03-02")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["code"], "APPROVAL_LEAVE_NOT_ELIGIBLE")

    def test_not_eligible_before_eligible_date_in_anniversary_year(self):
        res = self._create_leave(self.staff, start_date="2025-02-28", end_date="2025-02-28")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["code"], "APPROVAL_LEAVE_NOT_ELIGIBLE")

    def test_quota_on_eligible_year_and_next_year(self):
        self._auth(self.staff)
        balance = self.client.get("/api/approvals/leave-balance/", {"year": 2025})
        self.assertEqual(balance.status_code, 200)
        self.assertEqual(balance.data["data"]["total"], "12.0")
        self.assertEqual(balance.data["data"]["eligible_date"], "2025-03-02")
        later = self.client.get("/api/approvals/leave-balance/", {"year": 2026})
        self.assertEqual(later.data["data"]["total"], "12.0")
        res = self._create_leave(self.staff, start_date="2025-03-03", end_date="2025-03-03")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["data"]["leave_days"], "1.0")
        self.assertTrue(res.data["data"]["doc_no"].startswith("QJ-"))

    def test_exceeds_balance(self):
        res = self._create_leave(self.staff, start_date="2026-03-02", end_date="2026-03-13")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(Decimal(res.data["data"]["leave_days"]), Decimal("12"))
        again = self._create_leave(self.staff, start_date="2026-03-14", end_date="2026-03-14")
        self.assertEqual(again.status_code, 400)
        self.assertEqual(again.data["code"], "APPROVAL_LEAVE_BALANCE_INSUFFICIENT")
        self.assertEqual(again.data["errors"]["remaining"], "0.0")

    def test_sick_leave_does_not_consume_quota(self):
        self._create_leave(self.staff, start_date="2026-03-02", end_date="2026-03-13")
        self._auth(self.staff)
        sick = self.client.post(
            "/api/approvals/",
            {
                "form_type": "sick_leave",
                "start_date": "2026-03-18",
                "end_date": "2026-03-18",
                "start_half": "am",
                "end_half": "pm",
                "content": {"symptom": "发烧", "hospital": ""},
            },
            format="json",
        )
        self.assertEqual(sick.status_code, 201, sick.data)
        balance = self.client.get("/api/approvals/leave-balance/", {"year": 2026})
        self.assertEqual(balance.data["data"]["remaining"], "0.0")
        self.assertEqual(balance.data["data"]["used"], "12.0")

    def test_remote_leave_does_not_consume_quota(self):
        """居家办公类别不占用年假额度，且额度用尽后仍可申请。"""
        self._create_leave(self.staff, start_date="2026-03-02", end_date="2026-03-13")
        remote = self._create_leave(
            self.staff,
            start_date="2026-03-16",
            end_date="2026-03-20",
            content={
                "leave_category": "remote",
                "reason": "居家办公",
                "handover": "张三",
                "emergency_phone": "13800000000",
            },
        )
        self.assertEqual(remote.status_code, 201, remote.data)
        self.assertEqual(remote.data["data"]["leave_category"], "remote")
        balance = self.client.get("/api/approvals/leave-balance/", {"year": 2026})
        self.assertEqual(balance.data["data"]["used"], "12.0")
        self.assertEqual(balance.data["data"]["remaining"], "0.0")

    def test_reject_and_withdraw_release_balance(self):
        created = self._create_leave(self.staff, start_date="2026-03-02", end_date="2026-03-13")
        pk = created.data["data"]["id"]
        self._auth(self.admin)
        rejected = self.client.post(f"/api/approvals/{pk}/decision/", {"decision": "reject", "comment": "日期冲突"}, format="json")
        self.assertEqual(rejected.status_code, 200, rejected.data)
        self._auth(self.staff)
        again = self._create_leave(self.staff, start_date="2026-03-02", end_date="2026-03-02")
        self.assertEqual(again.status_code, 201, again.data)
        withdrawn = self.client.post(f"/api/approvals/{again.data['data']['id']}/withdrawal/", {}, format="json")
        self.assertEqual(withdrawn.status_code, 200)
        balance = self.client.get("/api/approvals/leave-balance/", {"year": 2026})
        self.assertEqual(balance.data["data"]["used"], "0.0")

    def test_decide_twice_conflicts(self):
        created = self._create_leave(self.staff)
        pk = created.data["data"]["id"]
        self._auth(self.admin)
        first = self.client.post(f"/api/approvals/{pk}/decision/", {"decision": "approve", "comment": ""}, format="json")
        self.assertEqual(first.status_code, 200, first.data)
        second = self.client.post(f"/api/approvals/{pk}/decision/", {"decision": "approve", "comment": ""}, format="json")
        self.assertEqual(second.status_code, 409)
        self.assertEqual(second.data["code"], "APPROVAL_STATUS_INVALID")

    def test_customer_forbidden_and_other_user_hidden(self):
        created = self._create_leave(self.staff)
        pk = created.data["data"]["id"]
        self._auth(self.customer)
        denied = self.client.get("/api/approvals/")
        self.assertEqual(denied.status_code, 403)
        self._auth(self.other)
        hidden = self.client.get(f"/api/approvals/{pk}/")
        self.assertEqual(hidden.status_code, 404)
        self._auth(self.admin)
        visible = self.client.get("/api/approvals/", {"scope": "todo"})
        self.assertEqual(visible.status_code, 200)
        self.assertGreaterEqual(visible.data["data"]["pagination"]["count"], 1)

    def test_anonymous_unauthorized(self):
        res = self.client.get("/api/approvals/")
        self.assertEqual(res.status_code, 401)

    def test_expense_requires_receipt_and_rejects_bad_files(self):
        self._auth(self.staff)
        missing = self.client.post(
            "/api/approvals/",
            {
                "form_type": "expense",
                "content": {
                    "expense_date": "2026-03-02",
                    "category": "traffic",
                    "items": [{"name": "出租车", "quantity": "1", "unit_price": "36", "remark": ""}],
                    "pay_method": "cash",
                    "payee": "本人",
                    "reason": "外出拜访",
                },
            },
            format="json",
        )
        self.assertEqual(missing.status_code, 400)
        self.assertEqual(missing.data["code"], "APPROVAL_ATTACHMENT_REQUIRED")

        text = SimpleUploadedFile("note.txt", b"hello", content_type="text/plain")
        bad = self.client.post(
            "/api/approvals/",
            {"data": "{}", "files": text},
            format="multipart",
        )
        self.assertIn(bad.status_code, (400,))

        huge = SimpleUploadedFile("big.png", b"x" * (10 * 1024 * 1024 + 1), content_type="image/png")
        payload = (
            '{"form_type":"expense","content":{"expense_date":"2026-03-02","category":"traffic",'
            '"items":[{"name":"出租车","quantity":"1","unit_price":"36","remark":""}],'
            '"pay_method":"cash","payee":"本人","reason":"外出拜访"}}'
        )
        too_big = self.client.post("/api/approvals/", {"data": payload, "files": huge}, format="multipart")
        self.assertEqual(too_big.status_code, 400)
        self.assertEqual(too_big.data["code"], "APPROVAL_ATTACHMENT_TOO_LARGE")

        image = SimpleUploadedFile("ticket.png", b"\x89PNG\r\n", content_type="image/png")
        ok_res = self.client.post("/api/approvals/", {"data": payload, "files": image}, format="multipart")
        self.assertEqual(ok_res.status_code, 201, ok_res.data)
        self.assertEqual(ok_res.data["data"]["amount"], "36.00")
        self.assertEqual(len(ok_res.data["data"]["attachments"]), 1)

    def test_holiday_off_still_counts_as_calendar_day(self):
        CalendarHoliday.objects.create(date=date(2026, 3, 4), name="假", day_type="off")
        res = self._create_leave(self.staff, start_date="2026-03-02", end_date="2026-03-04")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["data"]["leave_days"], "3.0")

    def test_weekend_leave_is_allowed(self):
        res = self._create_leave(self.staff, start_date="2026-03-07", end_date="2026-03-08")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["data"]["leave_days"], "2.0")

    def test_calendar_hides_customers_and_closed_requests(self):
        self.staff.first_name = "李四"
        self.staff.save(update_fields=["first_name"])
        pending = self._create_leave(self.staff, start_date="2026-03-07", end_date="2026-03-08")
        self.assertEqual(pending.status_code, 201, pending.data)
        approved = self._create_leave(self.staff, start_date="2026-03-09", end_date="2026-03-09")
        rejected = self._create_leave(self.staff, start_date="2026-03-10", end_date="2026-03-10")
        sick = self.client.post(
            "/api/approvals/",
            {
                "form_type": "sick_leave",
                "start_date": "2026-03-11",
                "end_date": "2026-03-11",
                "start_half": "am",
                "end_half": "pm",
                "content": {"symptom": "发烧", "hospital": ""},
            },
            format="json",
        )
        self.assertEqual(sick.status_code, 201, sick.data)
        self._auth(self.admin)
        ok_decision = self.client.post(
            f"/api/approvals/{approved.data['data']['id']}/decision/",
            {"decision": "approve", "comment": ""},
            format="json",
        )
        self.assertEqual(ok_decision.status_code, 200, ok_decision.data)
        bad_decision = self.client.post(
            f"/api/approvals/{rejected.data['data']['id']}/decision/",
            {"decision": "reject", "comment": "日期冲突"},
            format="json",
        )
        self.assertEqual(bad_decision.status_code, 200, bad_decision.data)

        self._auth(self.customer)
        denied = self.client.get("/api/approvals/calendar/", {"from": "2026-03-01", "to": "2026-03-31"})
        self.assertEqual(denied.status_code, 403)

        self._auth(self.other)
        listed = self.client.get("/api/approvals/calendar/", {"from": "2026-03-01", "to": "2026-03-31"})
        self.assertEqual(listed.status_code, 200, listed.data)
        rows = listed.data["data"]
        by_id = {row["id"]: row for row in rows}
        self.assertIn(pending.data["data"]["id"], by_id)
        self.assertIn(approved.data["data"]["id"], by_id)
        self.assertIn(sick.data["data"]["id"], by_id)
        self.assertNotIn(rejected.data["data"]["id"], by_id)
        pending_row = by_id[pending.data["data"]["id"]]
        self.assertEqual(pending_row["applicant_name"], "李四")
        self.assertEqual(pending_row["status"], "pending")
        self.assertEqual(by_id[approved.data["data"]["id"]]["status"], "approved")
        self.assertEqual(by_id[sick.data["data"]["id"]]["form_type"], "sick_leave")
        for row in rows:
            self.assertNotIn("content", row)
            self.assertNotIn("symptom", row)

        too_long = self.client.get("/api/approvals/calendar/", {"from": "2025-01-01", "to": "2026-03-31"})
        self.assertEqual(too_long.status_code, 400)
        self.assertEqual(too_long.data["code"], "VALIDATION_ERROR")

    def _translate(self, user, pk, target_lang="ko-KR"):
        self._auth(user)
        return self.client.post(
            f"/api/approvals/{pk}/translation/",
            {"target_lang": target_lang},
            format="json",
        )

    def test_translation_for_applicant_and_admin(self):
        created = self._create_leave(self.staff)
        pk = created.data["data"]["id"]

        def fake_translate(fields, target_lang, user_id=None):
            return {key: f"{target_lang}:{value}" for key, value in fields.items()}

        with patch("apps.approvals.views.translate_fields", side_effect=fake_translate):
            own = self._translate(self.staff, pk)
            admin_res = self._translate(self.admin, pk)
        self.assertEqual(own.status_code, 200, own.data)
        self.assertEqual(
            set(own.data["data"]["fields"]),
            {"content.reason", "content.handover"},
        )
        self.assertEqual(own.data["data"]["fields"]["content.reason"], "ko-KR:家中有事")
        self.assertNotIn("content.emergency_phone", own.data["data"]["fields"])
        self.assertEqual(admin_res.status_code, 200)
        self.assertEqual(set(admin_res.data["data"]["fields"]), set(own.data["data"]["fields"]))

    def test_translation_hidden_from_others_and_customers(self):
        created = self._create_leave(self.staff)
        pk = created.data["data"]["id"]
        with patch("apps.approvals.views.translate_fields") as mocked:
            hidden = self._translate(self.other, pk)
            denied = self._translate(self.customer, pk)
        self.assertEqual(hidden.status_code, 404)
        self.assertEqual(denied.status_code, 403)
        mocked.assert_not_called()

    def test_translation_not_configured_and_invalid_language(self):
        created = self._create_leave(self.staff)
        pk = created.data["data"]["id"]
        with patch(
            "apps.approvals.views.translate_fields",
            side_effect=GeminiNotConfiguredError("missing"),
        ):
            missing = self._translate(self.staff, pk)
        self.assertEqual(missing.status_code, 503)
        self.assertEqual(missing.data["code"], "GEMINI_NOT_CONFIGURED")
        bad = self._translate(self.staff, pk, target_lang="en-US")
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(bad.data["code"], "VALIDATION_ERROR")


def supply_body(**overrides):
    body = {
        "form_type": "supply_purchase",
        "title": "",
        "content": {
            "need_by_date": "2026-11-20",
            "category": "office",
            "reason": "办公用品补货",
            "items": [{"name": "纸巾", "quantity": 10, "unit_price": 5, "remark": ""}],
        },
    }
    body.update(overrides)
    return body


@override_settings(STORAGES=MEMORY_STORAGE)
class SupplyPurchaseApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="sp-admin", password="pass123", role="admin")
        self.purchase = User.objects.create_user(username="sp-buy", password="pass123", role="purchase")
        self.warehouse = User.objects.create_user(
            username="sp-wh", password="pass123", role="warehouse", hire_date=date(2020, 1, 1)
        )
        self.production = User.objects.create_user(
            username="sp-prod", password="pass123", role="production", hire_date=date(2020, 1, 1)
        )

    def _auth(self, user):
        self.client.force_authenticate(user=user)

    def _create_supply(self, user, **overrides):
        self._auth(user)
        return self.client.post("/api/approvals/", supply_body(**overrides), format="json")

    def test_any_internal_can_create_and_doc_prefix(self):
        created = self._create_supply(self.warehouse)
        self.assertEqual(created.status_code, 201, created.data)
        self.assertTrue(created.data["data"]["doc_no"].startswith("NG-"))
        self.assertEqual(created.data["data"]["amount"], "50.00")
        self.assertEqual(created.data["data"]["content"]["category"], "office")

    def test_purchase_can_decide_supply_but_not_leave(self):
        supply = self._create_supply(self.warehouse)
        supply_id = supply.data["data"]["id"]
        self._auth(self.purchase)
        ok_decide = self.client.post(
            f"/api/approvals/{supply_id}/decision/",
            {"decision": "approve", "comment": ""},
            format="json",
        )
        self.assertEqual(ok_decide.status_code, 200, ok_decide.data)
        self.assertEqual(ok_decide.data["data"]["status"], "approved")

        self._auth(self.warehouse)
        leave = self.client.post(
            "/api/approvals/",
            leave_body(
                start_date="2026-03-02",
                end_date="2026-03-02",
                content={
                    "leave_category": "personal",
                    "reason": "事假",
                    "handover": "李四",
                    "emergency_phone": "13900000000",
                },
            ),
            format="json",
        )
        self.assertEqual(leave.status_code, 201, leave.data)
        leave_id = leave.data["data"]["id"]
        self._auth(self.purchase)
        denied = self.client.post(
            f"/api/approvals/{leave_id}/decision/",
            {"decision": "approve", "comment": ""},
            format="json",
        )
        self.assertEqual(denied.status_code, 403)

    def test_warehouse_cannot_decide_supply(self):
        created = self._create_supply(self.production)
        pk = created.data["data"]["id"]
        self._auth(self.warehouse)
        denied = self.client.post(
            f"/api/approvals/{pk}/decision/",
            {"decision": "approve", "comment": ""},
            format="json",
        )
        self.assertEqual(denied.status_code, 403)

    def test_purchase_todo_only_supply_and_hidden_leave_detail(self):
        supply = self._create_supply(self.warehouse)
        self._auth(self.warehouse)
        leave = self.client.post(
            "/api/approvals/",
            leave_body(
                start_date="2026-03-02",
                end_date="2026-03-02",
                content={
                    "leave_category": "personal",
                    "reason": "事假",
                    "handover": "李四",
                    "emergency_phone": "13900000000",
                },
            ),
            format="json",
        )
        self.assertEqual(leave.status_code, 201, leave.data)
        self._auth(self.purchase)
        todo = self.client.get("/api/approvals/", {"scope": "todo"})
        self.assertEqual(todo.status_code, 200, todo.data)
        items = todo.data["data"]["items"]
        self.assertTrue(all(row["form_type"] == "supply_purchase" for row in items))
        self.assertTrue(any(row["id"] == supply.data["data"]["id"] for row in items))
        forbidden_type = self.client.get("/api/approvals/", {"scope": "todo", "form_type": "leave"})
        self.assertEqual(forbidden_type.status_code, 403)
        hidden = self.client.get(f"/api/approvals/{leave.data['data']['id']}/")
        self.assertEqual(hidden.status_code, 404)
        visible = self.client.get(f"/api/approvals/{supply.data['data']['id']}/")
        self.assertEqual(visible.status_code, 200)
        summary = self.client.get("/api/approvals/summary/")
        self.assertEqual(summary.status_code, 200)
        self.assertGreaterEqual(summary.data["data"]["todo_count"], 1)

    def test_admin_can_decide_supply(self):
        created = self._create_supply(self.production)
        pk = created.data["data"]["id"]
        self._auth(self.admin)
        decided = self.client.post(
            f"/api/approvals/{pk}/decision/",
            {"decision": "reject", "comment": "暂缓"},
            format="json",
        )
        self.assertEqual(decided.status_code, 200, decided.data)
        self.assertEqual(decided.data["data"]["status"], "rejected")
