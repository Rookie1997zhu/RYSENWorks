from datetime import date, timedelta
from decimal import Decimal

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.audit.models import AuditLog

from .cashflow import accountRows, asOf, balances, loanOutstanding, unassigned
from .models import AccountingAttachment, AccountingSettings, CashEntry, Expense, Payment, Payout
from .tests_base import AccountingTestCase

BASE = "/api/accounting/"


class CashflowTests(AccountingTestCase):
    def setUp(self):
        super().setUp()
        s = AccountingSettings.load()
        s.public_opening, s.public_start = Decimal("1000"), date(2026, 3, 1)
        s.private_opening, s.private_start = Decimal("0"), date(2026, 3, 1)
        s.opening_loan = Decimal("1000")
        s.save()
        order = self.makeOrder("F-1")
        self.order = order
        Payment.objects.create(order=order, paid_on=date(2026, 3, 3), amount=Decimal("500"), account="public", remitter="代付方")
        self.rent = Expense.objects.create(category="rent", year=2026, month=3, description="厂房租金", amount=Decimal("900"))
        Payout.objects.create(expense=self.rent, paid_on=date(2026, 3, 5), amount=Decimal("200"), account="public")
        Payout.objects.create(expense=self.rent, paid_on=date(2026, 2, 20), amount=Decimal("10"), account="public")   # 早于起算
        Payout.objects.create(expense=self.rent, paid_on=date(2026, 3, 15), amount=Decimal("70"), account="")         # 待补选
        Payout.objects.create(expense=self.rent, paid_on=date(2026, 2, 1), amount=Decimal("5"), account="")           # 早于起算，不提示
        Payout.objects.create(wage_year=2026, wage_month=3, paid_on=date(2026, 4, 10), amount=Decimal("100"), account="public")

    def _entry(self, **kw):
        body = {"account": "public", "direction": "in", "entry_on": "2026-03-20", "amount": "50",
                "title": "退税款", "kind": "tax_refund", **kw}
        return self.client.post(f"{BASE}cashflow/entries/", body, format="json")

    def _flow(self, account="public", month=3, year=2026):
        params = {"account": account, "year": year}
        if month:
            params["month"] = month
        return self.client.get(f"{BASE}cashflow/", params).data["data"]

    def test_rows_and_running_balance(self):
        self.assertEqual(self._entry().status_code, 201)
        self.assertEqual(self._entry(kind="transfer", direction="out", entry_on="2026-03-22", amount="300",
                                     title="转入私账", to_account="private").status_code, 201)
        march = self._flow()
        self.assertEqual(march["carry"], {"label": "month", "balance": "1000.00"})
        self.assertEqual([(r["source"], r["direction"], r["balance"]) for r in march["rows"]],
                         [("receipt", "in", "1500.00"), ("payout", "out", "1300.00"),
                          ("manual", "in", "1350.00"), ("manual", "out", "1050.00")])
        self.assertEqual(march["rows"][0]["title"], "代付方")
        self.assertEqual(march["totals"], {"in": "550.00", "out": "500.00", "closing": "1050.00"})
        self.assertEqual(march["unassigned"], {"count": 1, "amount": "70.00"})
        april = self._flow(month=4)
        self.assertEqual((april["carry"]["balance"], april["rows"][0]["source"], april["rows"][0]["balance"]),
                         ("1050.00", "wage", "950.00"))
        self.assertEqual(self._flow("private")["rows"][0]["balance"], "300.00")

    def test_delete_source_removes_row_and_transfer_pair(self):
        self.client.delete(f"{BASE}expenses/{self.rent.id}/")
        self.assertEqual([r["source"] for r in self._flow()["rows"]], ["receipt"])
        entry_id = self._entry(kind="transfer", direction="out", amount="300", title="转", to_account="private").data["data"]["id"]
        self.assertEqual(CashEntry.objects.count(), 2)
        self.client.delete(f"{BASE}cashflow/entries/{entry_id}/")
        self.assertEqual(CashEntry.objects.count(), 0)

    def test_loans_and_as_of(self):
        self._entry(account="private", kind="loan_in", direction="out", entry_on="2026-03-28", amount="200", title="股东借款")
        self._entry(account="private", kind="loan_out", entry_on="2026-04-02", amount="50", title="还款")
        self.assertEqual(CashEntry.objects.get(kind="loan_in").direction, "in")     # 方向按类型强制
        self.assertEqual(loanOutstanding(date(2026, 3, 31)), Decimal("1200"))
        self.assertEqual(loanOutstanding(date(2026, 4, 30)), Decimal("1150"))
        self.assertEqual(asOf(2025), date(2025, 12, 31))

    def test_loan_outstanding_ignores_entries_before_start(self):
        self._entry(account="private", kind="loan_in", entry_on="2026-03-28", amount="200", title="股东借款")
        s = AccountingSettings.load(); s.private_start = date(2026, 4, 1); s.save()
        self.assertEqual(loanOutstanding(date(2026, 4, 30)), Decimal("1000"))
        s.private_start = None; s.save()
        self.assertEqual(loanOutstanding(date(2026, 4, 30)), Decimal("1000"))
        s.private_start = date(2026, 3, 28); s.save()
        self.assertEqual(loanOutstanding(date(2026, 4, 30)), Decimal("1200"))

    def test_same_day_rows_keep_creation_order(self):
        day = date(2026, 3, 25)
        Payment.objects.create(order=self.order, paid_on=day, amount=Decimal("40"), account="public", remitter="同日收款")
        Payout.objects.create(expense=self.rent, paid_on=day, amount=Decimal("300"), account="public")
        self._entry(entry_on="2026-03-25", amount="7", title="同日手动")
        rows = [r for r in self._flow()["rows"] if r["date"] == "2026-03-25"]
        self.assertEqual([(r["source"], r["balance"]) for r in rows],
                         [("receipt", "1340.00"), ("payout", "1040.00"), ("manual", "1047.00")])

    def test_current_balance_null_when_start_in_future(self):
        s = AccountingSettings.load(); s.public_start = timezone.localdate() + timedelta(days=1); s.save()
        self.assertIsNone(self._flow(month=None, year=s.public_start.year)["current_balance"])

    def test_unconfigured_account_and_early_entry(self):
        s = AccountingSettings.load(); s.private_start = None; s.save()
        flow = self._flow("private")
        self.assertEqual((flow["configured"], flow["rows"]), (False, []))
        self.assertIsNone(balances(date(2026, 12, 31))["private"])
        unset = self._entry(account="private")
        self.assertEqual((unset.status_code, unset.data["code"]), (400, "ACCOUNTING_ACCOUNT_NOT_SET"))
        early = self._entry(entry_on="2026-02-28")                                   # 早于起算日期
        self.assertEqual((early.status_code, early.data["code"]), (400, "ACCOUNTING_BEFORE_START"))
        self.assertIn("entry_on", early.data["errors"])

    def test_new_receipt_requires_account_and_staff_forbidden(self):
        order = self.makeOrder("F-2")
        url = f"{BASE}ledger/{order.id}/payments/"
        self.assertEqual(self.client.post(url, {"paid_on": "2026-03-03", "amount": "1"}, format="json").status_code, 400)
        ok_res = self.client.post(url, {"paid_on": "2026-03-03", "amount": "1", "account": "private",
                                        "remitter": "X", "voucher_no": "BK-1"}, format="json")
        self.assertEqual(ok_res.status_code, 201)
        self.client.force_authenticate(self.staff)
        for path in ("cashflow/?account=public&year=2026", "cashflow/settings/", "cashflow/unassigned/"):
            self.assertEqual(self.client.get(f"{BASE}{path}").status_code, 403)

    # ---- 以下是补充的约定 ----

    def test_year_view_carries_previous_year_end(self):
        self._entry(entry_on="2026-03-20")
        year = self._flow(month=None)
        self.assertEqual(year["carry"], {"label": "year", "balance": "1000.00"})      # 起算日在年内：带期初
        self.assertEqual(len(year["rows"]), 4)
        self.assertEqual(year["totals"]["closing"], year["rows"][-1]["balance"])
        s = AccountingSettings.load(); s.public_start = date(2025, 6, 1); s.save()
        Payment.objects.create(order=self.order, paid_on=date(2025, 8, 1), amount=Decimal("40"), account="public")
        self.assertEqual(self._flow(month=None)["carry"]["balance"], "1040.00")
        self.assertEqual(self._flow(month=None, year=2027)["carry"]["balance"], self._flow(month=None)["totals"]["closing"])

    def test_period_before_start_date_carries_opening(self):
        february = self._flow(month=2)
        self.assertEqual((february["carry"]["balance"], february["rows"], february["totals"]["closing"]),
                         ("1000.00", [], "1000.00"))

    def test_balances_before_start_and_total(self):
        # 起算日期晚于 on 的账户那时还不存在：为 None，不拿期初余额充数
        self.assertEqual(balances(date(2026, 2, 1)), {"public": None, "private": None, "total": None})
        self.assertEqual(balances(date(2026, 3, 1))["public"], Decimal("1000"))
        s = AccountingSettings.load(); s.private_start = date(2026, 4, 1); s.save()
        self.assertEqual(balances(date(2026, 3, 31))["private"], None)
        s.private_start = date(2026, 3, 1); s.save()
        self.assertEqual(balances(date(2026, 3, 31))["public"], Decimal("1300"))
        s = AccountingSettings.load(); s.public_start = s.private_start = None; s.save()
        self.assertEqual(balances(date(2026, 3, 31)), {"public": None, "private": None, "total": None})
        s.private_start = date(2026, 3, 1); s.save()
        self.assertEqual(balances(date(2026, 3, 31))["total"], Decimal("0"))

    def test_unassigned_without_start_dates_and_null_paid_on(self):
        Payment.objects.create(order=self.order, paid_on=None, amount=Decimal("9"), account="")
        Payment.objects.create(order=self.order, paid_on=date(2026, 3, 9), amount=Decimal("8"), account="")
        hint = unassigned()
        self.assertEqual((hint["count"], hint["amount"]), (2, "78.00"))
        self.assertEqual({(i["type"], i["title"]) for i in hint["items"]}, {("payout", "房租水电 · 厂房租金"), ("payment", "ACME")})
        fields = {i["type"]: (i["category"], i["detail"], i["wage_month"]) for i in hint["items"]}
        self.assertEqual(fields, {"payout": ("rent", "厂房租金", None), "payment": ("receipt", "F-1", None)})
        s = AccountingSettings.load(); s.public_start = s.private_start = None; s.save()
        self.assertEqual(unassigned(), {"count": 0, "amount": "0.00", "items": []})
        res = self.client.get(f"{BASE}cashflow/unassigned/")
        self.assertEqual(res.data["data"]["count"], 0)

    def test_row_links_titles_and_payee(self):
        goods = Expense.objects.create(category="goods", settlement="cash", year=2026, month=3, description="纸箱",
                                       supplier="某供应商", amount=Decimal("100"))
        Payout.objects.create(expense=goods, paid_on=date(2026, 3, 6), amount=Decimal("10"), account="public")
        self._entry()
        rows = self._flow()["rows"]
        old = self.makeOrder("F-0", start_date=date(2025, 12, 20))        # 上一年的订单，今年收款
        Payment.objects.create(order=old, paid_on=date(2026, 3, 7), amount=Decimal("5"), account="public", remitter="老客户")
        rows = self._flow()["rows"]
        by = {r["title"]: r for r in rows}
        self.assertEqual(by["代付方"]["link"], {"order_id": self.order.id, "order_no": "F-1", "year": 2026})
        self.assertEqual(by["老客户"]["link"], {"order_id": old.id, "order_no": "F-0", "year": 2025})
        self.assertEqual(by["房租水电 · 厂房租金"]["link"], {"year": 2026, "month": 3, "tab": "rent"})
        self.assertEqual((by["货款 · 纸箱"]["payee"], by["房租水电 · 厂房租金"]["payee"]), ("某供应商", ""))
        fields = lambda r: (r["category"], r["detail"], r["wage_month"])  # noqa: E731
        self.assertEqual(fields(by["代付方"]), ("receipt", "F-1", None))
        self.assertEqual(fields(by["房租水电 · 厂房租金"]), ("rent", "厂房租金", None))
        self.assertEqual(fields(by["货款 · 纸箱"]), ("goods", "纸箱", None))
        self.assertIsNone(by["退税款"]["link"])
        self.assertEqual(by["退税款"]["entry_id"], CashEntry.objects.get().id)
        april = self._flow(month=4)["rows"][0]
        self.assertEqual((april["title"], april["link"]), ("工资 · 3月", {"year": 2026, "month": 3, "tab": "payroll"}))
        self.assertEqual(fields(april), ("payroll", "", 3))

    def test_receipt_title_falls_back_to_customer(self):
        Payment.objects.create(order=self.order, paid_on=date(2026, 3, 4), amount=Decimal("1"), account="public")
        self.assertEqual(self._flow()["rows"][1]["title"], "ACME")

    def test_transfer_validation(self):
        transfer = {"kind": "transfer", "to_account": "private", "title": "转"}
        self.assertEqual(self._entry(**{**transfer, "to_account": "public"}).status_code, 400)   # 同一账户
        self.assertEqual(self._entry(**{**transfer, "to_account": None}).status_code, 400)
        self.assertEqual(self._entry(**{**transfer, "entry_on": "2026-02-01"}).status_code, 400)
        s = AccountingSettings.load(); s.private_start = date(2026, 3, 25); s.save()
        self.assertEqual(self._entry(**transfer).data["code"], "ACCOUNTING_BEFORE_START")          # 早于转入账户起算日
        s.private_start = None; s.save()
        self.assertEqual(self._entry(**transfer).data["code"], "ACCOUNTING_ACCOUNT_NOT_SET")       # 转入账户未设置
        self.assertEqual(CashEntry.objects.count(), 0)

    def test_transfer_creates_linked_pair_and_ignores_direction(self):
        res = self._entry(kind="transfer", direction="in", amount="300", title="转", note="n", to_account="private")
        self.assertEqual(res.status_code, 201)
        out = CashEntry.objects.get(pk=res.data["data"]["id"])
        other = CashEntry.objects.exclude(pk=out.pk).get()
        self.assertEqual((out.account, out.direction, other.account, other.direction), ("public", "out", "private", "in"))
        self.assertEqual((out.pair_id, other.pair_id), (other.id, out.id))
        self.assertEqual((other.entry_on, other.amount, other.title, other.note),
                         (out.entry_on, out.amount, out.title, out.note))

    def test_patch_refused_on_transfer_but_allowed_on_manual(self):
        pk = self._entry(kind="transfer", amount="300", title="转", to_account="private").data["data"]["id"]
        other = CashEntry.objects.exclude(pk=pk).get()
        for row in (pk, other.id):
            res = self.client.patch(f"{BASE}cashflow/entries/{row}/", {"amount": "1"}, format="json")
            self.assertEqual((res.status_code, res.data["code"]), (400, "ACCOUNTING_TRANSFER_LOCKED"))
        normal = self._entry().data["data"]["id"]
        res = self.client.patch(f"{BASE}cashflow/entries/{normal}/", {"amount": "60", "title": "新"}, format="json")
        self.assertEqual((res.status_code, CashEntry.objects.get(pk=normal).amount), (200, Decimal("60")))
        self.assertEqual(self.client.patch(f"{BASE}cashflow/entries/{normal}/", {"entry_on": "2026-01-01"}, format="json").status_code, 400)
        res = self.client.patch(f"{BASE}cashflow/entries/{normal}/", {"kind": "transfer"}, format="json")
        self.assertEqual((res.status_code, res.data["code"]), (400, "ACCOUNTING_TRANSFER_LOCKED"))
        self.assertEqual(self.client.patch(f"{BASE}cashflow/entries/{normal}/", {"kind": "loan_out"}, format="json").status_code, 200)
        self.assertEqual(CashEntry.objects.get(pk=normal).direction, "out")

    def test_entry_validation(self):
        for bad in ({"amount": "0"}, {"title": ""}, {"direction": None, "kind": "other"}, {"account": "x"}):
            self.assertEqual(self._entry(**bad).status_code, 400, bad)

    def test_delete_transfer_removes_both_rows_attachments_and_audits(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings

        pk = self._entry(kind="transfer", amount="300", title="转", to_account="private").data["data"]["id"]
        other = CashEntry.objects.exclude(pk=pk).get()
        with override_settings(STORAGES={"default": {"BACKEND": "django.core.files.storage.InMemoryStorage"}}):
            for owner in (pk, other.id):
                res = self.client.post(f"{BASE}attachments/", {"owner_type": "entry", "owner_id": owner,
                                                               "file": SimpleUploadedFile("a.pdf", b"%PDF-1")}, format="multipart")
                self.assertEqual(res.status_code, 201)
            self.assertEqual(self.client.delete(f"{BASE}cashflow/entries/{other.id}/").status_code, 200)
        self.assertEqual((CashEntry.objects.count(), AccountingAttachment.objects.count()), (0, 0))
        self.assertEqual(AuditLog.objects.filter(target_type="accounting_entry", action=AuditLog.Action.DELETE).count(), 2)
        self.assertEqual(AuditLog.objects.filter(target_type="accounting_entry", action=AuditLog.Action.CREATE).count(), 2)

    def test_receipt_account_patch_rules(self):
        legacy = Payment.objects.create(order=self.order, paid_on=date(2026, 3, 9), amount=Decimal("5"))
        url = f"{BASE}payments/{legacy.id}/"
        self.assertEqual(self.client.patch(url, {"amount": "6"}, format="json").status_code, 200)    # 旧数据照改
        self.assertEqual(self.client.get(f"{BASE}cashflow/unassigned/").data["data"]["count"], 2)
        self.assertEqual(self.client.patch(url, {"account": "private"}, format="json").status_code, 200)
        self.assertEqual(self.client.get(f"{BASE}cashflow/unassigned/").data["data"]["count"], 1)
        self.assertEqual(self.client.patch(url, {"account": ""}, format="json").status_code, 400)
        self.assertEqual(Payment.objects.get(pk=legacy.id).account, "private")

    def test_settings_get_put_and_audit(self):
        url = f"{BASE}cashflow/settings/"
        self.assertEqual(self.client.get(url).data["data"], {
            "public_opening": "1000.00", "public_start": "2026-03-01", "private_opening": "0.00",
            "private_start": "2026-03-01", "opening_loan": "1000.00"})
        body = {"public_opening": "-20.5", "public_start": None, "private_opening": "5", "private_start": "2026-01-01",
                "opening_loan": "0"}
        res = self.client.put(url, body, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual((res.data["data"]["public_opening"], res.data["data"]["public_start"]), ("-20.50", None))
        self.assertIsNone(AccountingSettings.load().public_start)
        self.assertEqual(self.client.put(url, {**body, "opening_loan": "-1"}, format="json").status_code, 400)
        log = AuditLog.objects.filter(target_type="accounting_settings").get()
        self.assertEqual(log.action, AuditLog.Action.UPDATE)
        self.assertIn("opening_loan", log.changes)

    def test_query_count_does_not_grow_with_rows(self):
        def count():
            with CaptureQueriesContext(connection) as ctx:
                accountRows("public", 2026)
            return len(ctx)

        before = count()
        for day in range(1, 20):
            order = self.makeOrder(f"Q-{day}")
            Payment.objects.create(order=order, paid_on=date(2026, 5, day), amount=Decimal("1"), account="public")
            e = Expense.objects.create(category="goods", settlement="cash", year=2026, month=5, description="x",
                                       supplier="s", amount=Decimal("10"))
            Payout.objects.create(expense=e, paid_on=date(2026, 5, day), amount=Decimal("1"), account="public")
            Payout.objects.create(wage_year=2026, wage_month=day % 12 + 1, paid_on=date(2026, 5, day),
                                  amount=Decimal("1"), account="public")
            CashEntry.objects.create(account="public", direction="in", entry_on=date(2026, 5, day), amount=Decimal("1"),
                                     title="t", kind="other")
        self.assertEqual(count(), before)
        self.assertGreater(len(accountRows("public", 2026)["rows"]), 70)
