from datetime import date, timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.models import StaffWorkStatus
from apps.approvals.models import ApprovalRequest
from apps.workspace.weather import CACHE_KEY, fetchDongguanWeather

User = get_user_model()


class WorkspaceWeatherTests(TestCase):
    def setUp(self):
        cache.clear()
        self.admin = User.objects.create_user(username="wx_admin", password="pass", role="admin")
        self.customer = User.objects.create_user(
            username="wx_cust", password="pass", role="customer"
        )
        self.client = APIClient()
        self.today = date(2026, 11, 16)

    def tearDown(self):
        cache.clear()

    @override_settings(WEATHER_CACHE_SECONDS=600)
    def test_weather_cache_and_degrade(self):
        mock_resp = mock.Mock()
        mock_resp.raise_for_status = mock.Mock()
        mock_resp.json.return_value = {
            "current": {"temperature_2m": 26.5, "weather_code": 2},
        }
        mock_client = mock.MagicMock()
        mock_client.__enter__.return_value = mock_client
        mock_client.get.return_value = mock_resp

        with mock.patch("apps.workspace.weather.httpx.Client", return_value=mock_client):
            first = fetchDongguanWeather(today=self.today)
            second = fetchDongguanWeather(today=self.today)

        self.assertTrue(first["available"])
        self.assertEqual(first["temperature_c"], 26.5)
        self.assertEqual(first["weather_label"], "多云")
        self.assertEqual(first["weekday"], "monday")
        self.assertEqual(second["temperature_c"], 26.5)
        self.assertEqual(mock_client.get.call_count, 1)
        self.assertIsNotNone(cache.get(CACHE_KEY))

        cache.clear()
        with mock.patch(
            "apps.workspace.weather.httpx.Client",
            side_effect=RuntimeError("network down"),
        ):
            failed = fetchDongguanWeather(today=self.today)
        self.assertFalse(failed["available"])
        self.assertEqual(failed["as_of"], self.today.isoformat())
        self.assertEqual(failed["weekday"], "monday")

        self.client.force_authenticate(self.admin)
        with mock.patch(
            "apps.workspace.views.fetchDongguanWeather",
            return_value=failed,
        ):
            res = self.client.get("/api/workspace/weather/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["code"], "OK")
        self.assertFalse(res.data["data"]["available"])

        self.client.force_authenticate(self.customer)
        denied = self.client.get("/api/workspace/weather/")
        self.assertEqual(denied.status_code, 403)


class WorkspaceStaffStatusTests(TestCase):
    def setUp(self):
        self.today = date(2026, 11, 18)
        self.admin = User.objects.create_user(
            username="st_admin",
            password="pass",
            role="admin",
            first_name="Admin",
        )
        self.staff = User.objects.create_user(
            username="st_staff",
            password="pass",
            role="production",
            first_name="WU QIAO LIN",
            hire_date=date(2024, 3, 1),
        )
        self.other = User.objects.create_user(
            username="st_other",
            password="pass",
            role="purchase",
            first_name="HONG",
            hire_date=date(2020, 1, 1),
        )
        self.customer = User.objects.create_user(
            username="st_cust", password="pass", role="customer"
        )
        self.client = APIClient()

    def test_list_leave_priority_and_permissions(self):
        ApprovalRequest.objects.create(
            form_type=ApprovalRequest.FormType.LEAVE,
            status=ApprovalRequest.Status.APPROVED,
            doc_no="LV-WS-1",
            applicant=self.other,
            title="休假",
            start_date=self.today - timedelta(days=1),
            end_date=self.today + timedelta(days=1),
            leave_days=Decimal("3.0"),
        )
        ApprovalRequest.objects.create(
            form_type=ApprovalRequest.FormType.LEAVE,
            status=ApprovalRequest.Status.PENDING,
            doc_no="LV-WS-2",
            applicant=self.staff,
            title="待审休假",
            start_date=self.today + timedelta(days=10),
            end_date=self.today + timedelta(days=11),
            leave_days=Decimal("2.0"),
        )
        StaffWorkStatus.objects.create(
            user=self.staff,
            status=StaffWorkStatus.Status.REMOTE,
            updated_by=self.staff,
        )

        with mock.patch("apps.workspace.views.timezone.localdate", return_value=self.today):
            with mock.patch(
                "apps.workspace.staff_status.timezone.localdate",
                return_value=self.today,
            ):
                self.client.force_authenticate(self.admin)
                res = self.client.get("/api/workspace/staff-status/")

        self.assertEqual(res.status_code, 200)
        items = res.data["data"]["items"]
        by_id = {row["user_id"]: row for row in items}
        self.assertNotIn(self.customer.id, by_id)
        self.assertTrue(by_id[self.other.id]["on_leave"])
        self.assertEqual(by_id[self.other.id]["used_leave_days"], "3.0")
        self.assertEqual(by_id[self.other.id]["leave_total"], "12.0")
        self.assertEqual(by_id[self.other.id]["leave_remaining"], "9.0")
        self.assertTrue(by_id[self.other.id]["leave_eligible"])
        self.assertFalse(by_id[self.staff.id]["on_leave"])
        self.assertEqual(by_id[self.staff.id]["work_status"], "remote")
        self.assertEqual(by_id[self.staff.id]["used_leave_days"], "2.0")
        self.assertEqual(by_id[self.staff.id]["leave_total"], "12.0")
        self.assertEqual(by_id[self.staff.id]["leave_remaining"], "10.0")
        self.assertEqual(items[0]["user_id"], self.other.id)

        self.client.force_authenticate(self.staff)
        denied = self.client.patch(
            f"/api/workspace/staff-status/{self.other.id}/",
            {"status": "travel"},
            format="json",
        )
        self.assertEqual(denied.status_code, 403)

        ok_self = self.client.patch(
            f"/api/workspace/staff-status/{self.staff.id}/",
            {"status": "travel", "note": "深圳"},
            format="json",
        )
        self.assertEqual(ok_self.status_code, 200)
        self.assertEqual(ok_self.data["data"]["work_status"], "travel")
        self.staff.work_status.refresh_from_db()
        self.assertEqual(self.staff.work_status.status, "travel")

        self.client.force_authenticate(self.admin)
        admin_ok = self.client.patch(
            f"/api/workspace/staff-status/{self.staff.id}/",
            {"status": "on_site"},
            format="json",
        )
        self.assertEqual(admin_ok.status_code, 200)

        self.client.force_authenticate(self.customer)
        cust = self.client.get("/api/workspace/staff-status/")
        self.assertEqual(cust.status_code, 403)
