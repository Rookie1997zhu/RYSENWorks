from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from apps.audit.models import AuditLog

from .models import AccountingAttachment, Employee, Expense, MonthlyPay, Payout
from .payouts import overLimit, wageDue, wagePaid
from .tests_base import AccountingTestCase

BASE = "/api/accounting/"


class ExpensePayoutTests(AccountingTestCase):
    def _expense(self, **kw):
        body = {"category": "rent", "year": 2026, "month": 3, "description": "厂房租金", "amount": "100", **kw}
        return self.client.post(f"{BASE}expenses/", body, format="json")

    def _rows(self, category="rent"):
        return self.client.get(f"{BASE}expenses/", {"year": 2026, "month": 3, "category": category}).data["data"]

    def test_unpaid_then_two_payouts(self):
        eid = self._expense().data["data"]["id"]
        self.assertEqual(self._rows()["totals"], {"amount": "100.00", "paid": "0.00", "unpaid": "100.00"})
        for day, amount in (("2026-03-12", "30"), ("2026-04-02", "50")):
            res = self.client.post(f"{BASE}payouts/", {"expense": eid, "paid_on": day, "amount": amount, "account": "public"}, format="json")
            self.assertEqual(res.status_code, 201)
        item = self._rows()["items"][0]
        self.assertEqual((item["paid"], item["unpaid"], item["paid_on"], item["payout_count"]),
                         ("80.00", "20.00", "2026-04-02", 2))  # 4 月付的仍算在 3 月这条费用上

    def test_first_payout_and_limits(self):
        res = self._expense(first_payout={"paid_on": "2026-03-30", "amount": "100", "account": "private"})
        eid = res.data["data"]["id"]
        self.assertEqual(Payout.objects.filter(expense_id=eid, account="private").count(), 1)
        over = self.client.post(f"{BASE}payouts/", {"expense": eid, "paid_on": "2026-03-31", "amount": "0.01", "account": "public"}, format="json")
        self.assertEqual(over.status_code, 400)                      # 已付不能大于金额
        self.assertEqual(over.data["code"], "ACCOUNTING_PAID_OVER_AMOUNT")
        self.assertIn("amount", over.data["errors"])
        lowered = self.client.patch(f"{BASE}expenses/{eid}/", {"amount": "99"}, format="json")
        self.assertEqual((lowered.status_code, lowered.data["code"]), (400, "ACCOUNTING_AMOUNT_BELOW_PAID"))  # 金额不能小于已付
        self.assertIn("amount", lowered.data["errors"])
        no_account = self.client.post(f"{BASE}payouts/", {"expense": eid, "paid_on": "2026-03-31", "amount": "1"}, format="json")
        self.assertEqual(no_account.status_code, 400)                # 新付款必须选账户

    def test_goods_needs_settlement_and_delete_cascades(self):
        self.assertEqual(self._expense(category="goods", supplier="永兴纸品").status_code, 400)
        res = self._expense(category="goods", supplier="永兴纸品", settlement="monthly",
                            first_payout={"paid_on": "2026-03-30", "amount": "10", "account": "public"})
        eid = res.data["data"]["id"]
        self.assertEqual(self.client.delete(f"{BASE}expenses/{eid}/").status_code, 200)
        self.assertEqual(Payout.objects.count(), 0)
        kinds = set(AuditLog.objects.values_list("target_type", flat=True))
        self.assertLessEqual({"accounting_expense", "accounting_payout"}, kinds)

    def test_staff_forbidden(self):
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.get(f"{BASE}payouts/", {"wage_year": 2026, "wage_month": 3}).status_code, 403)

    def test_settlement_cleared_for_non_goods(self):
        self.assertEqual(self._expense(settlement="cash").status_code, 400)
        res = self._expense(category="goods", supplier="永兴", settlement="cash")
        self.assertEqual(res.status_code, 201)
        eid = res.data["data"]["id"]
        patched = self.client.patch(f"{BASE}expenses/{eid}/", {"category": "rent"}, format="json")
        self.assertEqual(patched.status_code, 400)

    def test_invalid_first_payout_is_atomic(self):
        for bad in (
            {"paid_on": "2026-03-30", "amount": "100"},  # 缺账户
            {"paid_on": "2026-03-30", "amount": "0", "account": "public"},
            {"paid_on": "2026-03-30", "amount": "100.01", "account": "public"},  # 超过金额
        ):
            self.assertEqual(self._expense(first_payout=bad).status_code, 400, bad)
        over = self._expense(first_payout={"paid_on": "2026-03-30", "amount": "100.01", "account": "public"})
        self.assertEqual(over.data["code"], "ACCOUNTING_PAID_OVER_AMOUNT")
        self.assertEqual(self._expense(first_payout={"paid_on": "2026-03-30", "amount": "1"}).data["code"],
                         "VALIDATION_ERROR")                         # 普通校验错误仍是通用码
        self.assertEqual(Expense.objects.count(), 0)
        self.assertEqual(Payout.objects.count(), 0)

    def test_first_payout_audited_separately(self):
        self._expense(first_payout={"paid_on": "2026-03-30", "amount": "10", "account": "public"})
        self.assertEqual(AuditLog.objects.filter(target_type="accounting_expense", action="create").count(), 1)
        self.assertEqual(AuditLog.objects.filter(target_type="accounting_payout", action="create").count(), 1)

    def test_patch_payout_amount_respects_limit(self):
        eid = self._expense().data["data"]["id"]
        a = self.client.post(f"{BASE}payouts/", {"expense": eid, "paid_on": "2026-03-12", "amount": "60", "account": "public"}, format="json").data["data"]["id"]
        self.client.post(f"{BASE}payouts/", {"expense": eid, "paid_on": "2026-03-13", "amount": "30", "account": "public"}, format="json")
        res = self.client.patch(f"{BASE}payouts/{a}/", {"amount": "71"}, format="json")
        self.assertEqual((res.status_code, res.data["code"]), (400, "ACCOUNTING_PAID_OVER_AMOUNT"))
        self.assertEqual(self.client.patch(f"{BASE}payouts/{a}/", {"amount": "70"}, format="json").status_code, 200)
        self.assertEqual(self._rows()["totals"]["unpaid"], "0.00")

    def test_payout_owner_exactly_one(self):
        eid = self._expense().data["data"]["id"]
        base = {"paid_on": "2026-03-12", "amount": "1", "account": "public"}
        for body in (
            {**base},
            {**base, "expense": eid, "wage_year": 2026, "wage_month": 3},
            {**base, "wage_year": 2026},
            {**base, "expense": eid, "wage_month": 3},
        ):
            self.assertEqual(self.client.post(f"{BASE}payouts/", body, format="json").status_code, 400, body)
        self.assertEqual(Payout.objects.count(), 0)

    def test_payout_owner_cannot_change_to_invalid(self):
        eid = self._expense().data["data"]["id"]
        pid = self.client.post(f"{BASE}payouts/", {"expense": eid, "paid_on": "2026-03-12", "amount": "1", "account": "public"}, format="json").data["data"]["id"]
        res = self.client.patch(f"{BASE}payouts/{pid}/", {"wage_year": 2026, "wage_month": 3}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_list_payouts_by_expense(self):
        eid = self._expense().data["data"]["id"]
        other = self._expense().data["data"]["id"]
        for target in (eid, other):
            self.client.post(f"{BASE}payouts/", {"expense": target, "paid_on": "2026-03-12", "amount": "5", "account": "public"}, format="json")
        items = self.client.get(f"{BASE}payouts/", {"expense": eid}).data["data"]["items"]
        self.assertEqual([i["expense"] for i in items], [eid])
        self.assertEqual(self.client.get(f"{BASE}payouts/").status_code, 400)

    def test_expense_rows_query_count_constant(self):
        for _ in range(5):
            eid = self._expense().data["data"]["id"]
            Payout.objects.create(expense_id=eid, paid_on="2026-03-12", amount=Decimal("1"), account="public")
        with self.assertNumQueries(2):
            self.client.get(f"{BASE}expenses/", {"year": 2026, "month": 3, "category": "rent"})

    @override_settings(STORAGES={"default": {"BACKEND": "django.core.files.storage.InMemoryStorage"}})
    def test_delete_expense_removes_payout_attachments(self):
        eid = self._expense(first_payout={"paid_on": "2026-03-30", "amount": "10", "account": "public"}).data["data"]["id"]
        pid = Payout.objects.get(expense_id=eid).id
        up = self.client.post(
            f"{BASE}attachments/",
            {"owner_type": "payout", "owner_id": pid, "file": SimpleUploadedFile("r.pdf", b"%PDF-1")},
            format="multipart",
        )
        self.assertEqual(up.status_code, 201, up.data)
        self.assertEqual(self.client.delete(f"{BASE}expenses/{eid}/").status_code, 200)
        self.assertEqual(AccountingAttachment.objects.count(), 0)
        self.assertEqual(Payout.objects.count(), 0)


class WagePayoutTests(AccountingTestCase):
    def test_wage_payout_crud_and_helpers(self):
        emp = Employee.objects.create(name="张三", group="production")
        MonthlyPay.objects.create(employee=emp, year=2026, month=3, amount=Decimal("500"), group="production")
        self.assertEqual(wageDue(2026, 3), Decimal("500"))
        self.assertEqual(wageDue(2026, 4), Decimal("0"))
        res = self.client.post(f"{BASE}payouts/", {"wage_year": 2026, "wage_month": 3, "paid_on": "2026-03-31", "amount": "200", "account": "private"}, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        pid = res.data["data"]["id"]
        self.assertEqual(wagePaid(2026, 3), Decimal("200"))
        items = self.client.get(f"{BASE}payouts/", {"wage_year": 2026, "wage_month": 3}).data["data"]["items"]
        self.assertEqual([i["id"] for i in items], [pid])
        self.assertEqual(self.client.patch(f"{BASE}payouts/{pid}/", {"amount": "250"}, format="json").status_code, 200)
        self.assertEqual(self.client.delete(f"{BASE}payouts/{pid}/").status_code, 200)
        self.assertEqual(wagePaid(2026, 3), Decimal("0"))


class OverLimitTests(AccountingTestCase):
    def test_over_limit(self):
        self.assertFalse(overLimit(Decimal("100"), Decimal("60"), Decimal("40")))
        self.assertTrue(overLimit(Decimal("100"), Decimal("60"), Decimal("40.01")))
