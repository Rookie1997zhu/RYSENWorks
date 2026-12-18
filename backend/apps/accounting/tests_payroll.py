from datetime import time
from decimal import Decimal

from .models import Attendance, Employee, MonthlyPay, Payout
from .tests_base import AccountingTestCase
from .views_payroll import attendanceHours

BASE = "/api/accounting/"


class HoursTests(AccountingTestCase):
    def test_hours_normal(self):
        self.assertEqual(attendanceHours(time(8, 30), time(17, 30), 60, "normal"), Decimal("8.0"))

    def test_hours_overnight(self):
        self.assertEqual(attendanceHours(time(22, 0), time(6, 0), 0, "normal"), Decimal("8.0"))

    def test_hours_leave_is_zero(self):
        self.assertEqual(attendanceHours(time(8, 0), time(17, 0), 0, "leave"), Decimal("0.0"))
        self.assertEqual(attendanceHours(None, None, 0, "normal"), Decimal("0.0"))


class PayrollTests(AccountingTestCase):
    def setUp(self):
        super().setUp()
        res = self.client.post(f"{BASE}employees/", {"name": "A", "group": "management"}, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        self.eid = res.data["data"]["id"]

    def _month(self, month=11):
        return self.client.get(f"{BASE}payroll/2026/{month}/").data["data"]

    def _pay(self, amount="12500", month=11):
        return self.client.put(f"{BASE}payroll/2026/{month}/{self.eid}/", {"amount": amount}, format="json")

    def _attend(self, day="2026-11-02"):
        return self.client.post(
            f"{BASE}attendance/",
            {"employee": self.eid, "work_date": day, "clock_in": "08:30", "clock_out": "17:30",
             "break_minutes": 60, "status": "normal"},
            format="json",
        )

    def test_month_lists_records_and_totals(self):
        self.assertEqual(self._pay().status_code, 200)
        self.assertEqual(self._pay("13000").status_code, 200)
        self.assertEqual(MonthlyPay.objects.count(), 1)
        self.assertEqual(self._attend().status_code, 201)
        data = self._month()
        row = data["employees"][0]
        self.assertEqual((row["pay"]["amount"], row["days"], row["hours"]), ("13000.00", 1, "8.0"))
        self.assertEqual(data["totals"], {"management": "13000.00", "production": "0.00", "labor": "13000.00", "paid": "0.00", "unpaid": "13000.00"})

    def test_duplicate_day_rejected(self):
        self.assertEqual(self._attend().status_code, 201)
        self.assertEqual(self._attend().status_code, 400)
        self.assertEqual(Attendance.objects.count(), 1)

    def test_pay_group_snapshot(self):
        self._pay()
        self.client.patch(f"{BASE}employees/{self.eid}/", {"group": "production"}, format="json")
        data = self._month()
        self.assertEqual(data["totals"]["management"], "12500.00")
        self.assertEqual(data["totals"]["production"], "0.00")
        self.assertEqual(data["employees"][0]["group"], "management")

    def test_delete_employee_with_history_deactivates(self):
        self._pay()
        self.assertEqual(self.client.delete(f"{BASE}employees/{self.eid}/").status_code, 200)
        self.assertFalse(Employee.objects.get(pk=self.eid).active)
        self.assertEqual(len(self._month()["employees"]), 1)
        self.assertEqual(len(self._month(12)["employees"]), 0)

    def test_delete_employee_without_history_removes(self):
        self.client.delete(f"{BASE}employees/{self.eid}/")
        self.assertFalse(Employee.objects.filter(pk=self.eid).exists())

    def test_non_admin_forbidden(self):
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.get(f"{BASE}payroll/2026/11/").status_code, 403)
        self.assertEqual(self._pay().status_code, 403)
        self.assertEqual(self._attend().status_code, 403)
        self.assertEqual(self.client.post(f"{BASE}employees/", {}, format="json").status_code, 403)

    def test_wage_payouts(self):
        for name, amount in (("甲", "300"), ("乙", "200")):
            e = Employee.objects.create(name=name, group="production")
            self.client.put(f"{BASE}payroll/2026/3/{e.id}/", {"amount": amount}, format="json")
        post = lambda amount, account: self.client.post(f"{BASE}payouts/", {
            "wage_year": 2026, "wage_month": 3, "paid_on": "2026-04-10", "amount": amount, "account": account}, format="json")
        first = post("300", "public")
        self.assertEqual(first.status_code, 201)
        self.assertEqual(post("150", "private").status_code, 201)
        totals = self.client.get(f"{BASE}payroll/2026/3/").data["data"]["totals"]
        self.assertEqual((totals["labor"], totals["paid"], totals["unpaid"]), ("500.00", "450.00", "50.00"))
        over = post("50.01", "public")
        self.assertEqual((over.status_code, over.data["code"]), (400, "ACCOUNTING_PAID_OVER_AMOUNT"))  # 已付不能大于应发
        self.assertEqual(post("50.00", "public").status_code, 201)
        # PATCH 不把自己算进“其他已付”：已付满 500，把 300 改成 300 仍可，改成 300.01 不行
        url = f"{BASE}payouts/{first.data['data']['id']}/"
        self.assertEqual(self.client.patch(url, {"amount": "300"}, format="json").status_code, 200)
        self.assertEqual(self.client.patch(url, {"amount": "300.01"}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(url, {"amount": "250"}, format="json").status_code, 200)
        e = Employee.objects.get(name="乙")
        # 应发不能降到已发以下
        lowered = self.client.put(f"{BASE}payroll/2026/3/{e.id}/", {"amount": "100"}, format="json")
        self.assertEqual((lowered.status_code, lowered.data["code"]), (400, "ACCOUNTING_WAGE_BELOW_PAID"))
        self.assertEqual(self.client.put(f"{BASE}payroll/2026/3/{e.id}/", {"amount": "150"}, format="json").status_code, 200)

    def test_wage_payout_on_month_without_pay_rows(self):
        res = self.client.post(f"{BASE}payouts/", {"wage_year": 2026, "wage_month": 7, "paid_on": "2026-08-10",
                                                   "amount": "1", "account": "public"}, format="json")
        self.assertEqual((res.status_code, res.data["code"]), (400, "ACCOUNTING_PAID_OVER_AMOUNT"))
        self.assertFalse(Payout.objects.exists())
