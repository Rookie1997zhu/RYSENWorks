from datetime import date
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

from django.utils import timezone
from openpyxl import load_workbook

from .models import (
    AccountingSettings, CashEntry, Employee, Expense, MonthlyPay, OrderLedger, Payment, Payout,
)
from .report_export import SHEETS
from .summary import yearSummary
from .tests_base import AccountingTestCase

BASE = "/api/accounting/"


class ReportExportTests(AccountingTestCase):
    def _book(self, year=2026):
        res = self.client.post(f"{BASE}report/export/", {"year": year}, format="json")
        self.assertEqual(res.status_code, 200)
        return load_workbook(BytesIO(res.content))

    def _values(self, ws):
        return [[c for c in row] for row in ws.iter_rows(values_only=True)]

    def _labels(self, ws):
        """汇总表：标签 → 右邻单元格的值（A→B、C→D 两列）。"""
        found = {}
        for row in self._values(ws):
            for label, value in ((row[0], row[1]), (row[2], row[3])):
                if isinstance(label, str) and label.endswith("："):
                    found[label] = value
        return found

    def _order(self, no, amount, start=date(2026, 3, 2)):
        order = self.makeOrder(no, start_date=start)
        OrderLedger.objects.create(order=order, amount_override=Decimal(amount))
        return order

    def test_sheets_and_figures(self):
        s = AccountingSettings.load()
        s.public_opening, s.public_start, s.opening_loan = Decimal("1000"), date(2026, 1, 1), Decimal("300")
        s.save()
        order = self.makeOrder("R-1", start_date=date(2026, 3, 2))
        OrderLedger.objects.create(order=order, amount_override=Decimal("900"))
        Payment.objects.create(order=order, paid_on=date(2026, 3, 3), amount=Decimal("500"), account="public",
                               remitter="代付方", voucher_no="BK-1")
        CashEntry.objects.create(account="public", direction="in", entry_on=date(2026, 3, 20), amount=Decimal("50"),
                                 title="退税款", kind="tax_refund")
        rent = Expense.objects.create(category="rent", year=2026, month=3, description="厂房", amount=Decimal("350"))
        Payout.objects.create(expense=rent, paid_on=date(2026, 3, 30), amount=Decimal("317"), account="public")
        Expense.objects.create(category="goods", settlement="monthly", supplier="永兴纸品", year=2026, month=3,
                               description="IN BOX", amount=Decimal("80"))
        book = self._book()
        self.assertEqual(book.sheetnames, SHEETS)
        march = next(r for r in self._values(book["房租水电"]) if r[1] == 3)
        self.assertEqual(march[2:5], [350, 317, 33])
        self.assertEqual(str(march[5])[:10], "2026-03-30")
        bank = self._values(book["银行进账明细"])
        self.assertTrue(any(r[1] == "BK-1" and r[2] == "代付方" and r[4] == 500 for r in bank))
        self.assertFalse(any("退税款" in [str(c) for c in r] for r in bank))            # 非订单进账不在这张表
        self.assertTrue(any(r[0] == "永兴纸品" and r[1] == 80 for r in self._values(book["月结款"])))
        flat = [c for r in self._values(book["汇总"]) for c in r]
        self.assertIn(1233, flat)        # 公账余额 1000 + 500 + 50 − 317
        self.assertIn(300, flat)         # 未还借款

    def test_staff_forbidden(self):
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.post(f"{BASE}report/export/", {"year": 2026}, format="json").status_code, 403)

    def test_bad_year_is_400(self):
        for body in ({}, {"year": 1999}, {"year": 2101}, {"year": "abc"}):
            res = self.client.post(f"{BASE}report/export/", body, format="json")
            self.assertEqual(res.status_code, 400, body)

    def test_response_headers(self):
        res = self.client.post(f"{BASE}report/export/", {"year": 2026}, format="json")
        self.assertIn("spreadsheetml", res["Content-Type"])
        self.assertEqual(res["Content-Disposition"], 'attachment; filename="report.xlsx"')

    def test_titles_and_headers_follow_template(self):
        book = self._book(2027)
        self.assertEqual(book["工资"]["A1"].value, "2027年度工资")
        self.assertEqual(book["社保"]["A1"].value, "2027年社保费用")
        self.assertEqual(book["房租水电"]["A1"].value, "2027年房租水电")
        self.assertEqual(book["伙食费"]["A1"].value, "2027年伙食费 (식사비용)")
        self.assertEqual(book["样品费"]["A1"].value, "2027年样品费(샘플비용)")
        self.assertEqual(book["不良替换"]["A1"].value, "2027年不良替换")
        self.assertEqual(book["其他"]["A1"].value, "2027年其他费用")
        self.assertEqual(book["私账"]["A1"].value, "2027年私账进出明细")
        self.assertEqual(book["公账"]["A1"].value, "2027年公账进出明细")
        self.assertEqual(book["银行进账明细"]["A1"].value, "2027年银行卡进帐明细")
        self.assertEqual(book["月结款"]["A1"].value, "月 结 货 款")
        self.assertEqual(book["订单"]["A1"].value, "2027年度订单")
        self.assertEqual(book["汇总"]["A2"].value, "汇总 (요약)")
        self.assertEqual([c.value for c in book["工资"][2]],
                         ["序号", "月份", "金额", "已付", "未付", "付款时间", "备注"])
        self.assertEqual(book["订单"]["A2"].value, "订单编号\n(Order No)")
        self.assertEqual(book["公账"]["F4"].value, "供应商名称")
        self.assertEqual(book["私账"]["F4"].value, "供应商&名称用途")

    def test_bank_total_equals_customer_received_including_next_year_receipt(self):
        a = self._order("B-1", "900")
        b = self._order("B-2", "400", start=date(2026, 8, 1))
        Payment.objects.create(order=a, paid_on=date(2026, 3, 3), amount=Decimal("500"))
        Payment.objects.create(order=a, paid_on=date(2027, 1, 5), amount=Decimal("120.50"))   # 次年的收款也算已收
        Payment.objects.create(order=b, paid_on=None, amount=Decimal("10"))                   # 没填日期的老记录
        other = self._order("B-3", "100", start=date(2025, 12, 30))                           # 别的年度的订单
        Payment.objects.create(order=other, paid_on=date(2026, 2, 1), amount=Decimal("77"))
        book = self._book()
        bank = self._values(book["银行进账明细"])
        total = next(r for r in bank if r[0] == "合计")
        received = float(yearSummary(2026)["customer"]["received"])
        self.assertEqual(received, 630.5)
        self.assertEqual(total[4], received)
        self.assertEqual(self._labels(book["汇总"])["订单已付金额(고객 지불금액)："], received)
        self.assertEqual(self._labels(book["汇总"])["银行进账明细(은행영수)："], received)
        dates = [str(r[0])[:10] for r in bank[2:-1]]
        self.assertEqual(dates, ["2026-03-03", "2027-01-05", "None"])                       # 按日期排，无日期的在后

    def test_expense_sheet_paid_counts_for_owner_month_and_total_row(self):
        mar = Expense.objects.create(category="sample", year=2026, month=3, description="a", amount=Decimal("100"),
                                     note="加急")
        Expense.objects.create(category="sample", year=2026, month=3, description="b", amount=Decimal("50"),
                               note="加急")
        Expense.objects.create(category="sample", year=2026, month=3, description="c", amount=Decimal("10"),
                               note="快递")
        Expense.objects.create(category="sample", year=2026, month=5, description="d", amount=Decimal("40"))
        Payout.objects.create(expense=mar, paid_on=date(2026, 4, 9), amount=Decimal("60"))   # 付款日在下月
        Payout.objects.create(expense=mar, paid_on=date(2026, 3, 1), amount=Decimal("15"))
        Expense.objects.create(category="rent", year=2026, month=3, description="r", amount=Decimal("999"))
        rows = self._values(self._book()["样品费"])
        self.assertEqual([r[0] for r in rows[2:14]], list(range(1, 13)))
        self.assertEqual([r[1] for r in rows[2:14]], list(range(1, 13)))
        march, april, may = rows[4], rows[5], rows[6]
        self.assertEqual(march[2:5], [160, 75, 85])
        self.assertEqual(str(march[5])[:10], "2026-04-09")                                  # 最近一笔付款日
        self.assertEqual(march[6], "加急；快递")
        self.assertEqual(april[2:6], [0, 0, 0, None])
        self.assertEqual(may[2:5], [40, 0, 40])
        self.assertIsNone(may[5])
        self.assertEqual(rows[14][0], "合计")
        self.assertEqual(rows[14][2:5], [200, 75, 125])

    def test_wage_sheet_uses_wages_due_and_wage_payouts(self):
        worker = Employee.objects.create(name="老王", group="production")
        boss = Employee.objects.create(name="李总", group="management")
        MonthlyPay.objects.create(employee=worker, year=2026, month=2, amount=Decimal("3000"), group="production")
        MonthlyPay.objects.create(employee=boss, year=2026, month=2, amount=Decimal("5000"), group="management")
        Payout.objects.create(wage_year=2026, wage_month=2, paid_on=date(2026, 3, 5), amount=Decimal("6000"))
        feb = self._values(self._book()["工资"])[3]
        self.assertEqual(feb[:5], [2, 2, 8000, 6000, 2000])
        self.assertEqual(str(feb[5])[:10], "2026-03-05")
        self.assertIsNone(feb[6])

    def test_monthly_goods_only_unpaid_monthly(self):
        owed = Expense.objects.create(category="goods", settlement="monthly", supplier="甲", year=2026, month=3,
                                      description="箱", amount=Decimal("100"), note="含运费")
        Payout.objects.create(expense=owed, paid_on=date(2026, 3, 9), amount=Decimal("40"))
        done = Expense.objects.create(category="goods", settlement="monthly", supplier="乙", year=2026, month=4,
                                      description="袋", amount=Decimal("70"))
        Payout.objects.create(expense=done, paid_on=date(2026, 4, 9), amount=Decimal("70"))
        Expense.objects.create(category="goods", settlement="cash", supplier="丙", year=2026, month=5,
                               description="纸", amount=Decimal("55"))
        Expense.objects.create(category="goods", settlement="monthly", supplier="丁", year=2025, month=5,
                               description="旧", amount=Decimal("9"))
        rows = self._values(self._book()["月结款"])
        self.assertEqual(rows[2][:3], ["甲", 60, "3月"])
        self.assertIn("箱", rows[2][3])
        self.assertIn("含运费", rows[2][3])
        self.assertEqual(rows[3][0], "合计")
        self.assertEqual(rows[3][1], 60)
        self.assertEqual(len(rows), 4)

    def test_orders_sheet_groups_and_totals(self):
        a = self._order("O-1", "900")
        self._order("O-2", "100", start=date(2026, 4, 1))
        Payment.objects.create(order=a, paid_on=date(2026, 3, 3), amount=Decimal("500"))
        Payment.objects.create(order=a, paid_on=date(2026, 5, 3), amount=Decimal("100"))
        rows = self._values(self._book()["订单"])
        self.assertEqual(rows[2][0], "ACME")
        first = rows[3]
        self.assertEqual(first[0], "O-1")
        self.assertEqual(first[1], "ACME")
        self.assertEqual(first[3:7], [100, 900, 600, 300])
        self.assertEqual(str(first[7])[:10], "2026-05-03")                                  # 最近一笔收款日期
        second = rows[4]
        self.assertEqual((second[0], second[5], second[7]), ("O-2", None, None))
        self.assertEqual(rows[5][0], "合计")
        self.assertEqual(rows[5][4:7], [1000, 600, 400])
        self.assertEqual(rows[6][0], "总计")
        self.assertEqual(rows[6][4:7], [1000, 600, 400])

    def test_account_sheet_rows(self):
        s = AccountingSettings.load()
        s.private_opening, s.private_start = Decimal("200"), date(2026, 1, 1)
        s.save()
        order = self._order("P-1", "900")
        Payment.objects.create(order=order, paid_on=date(2026, 3, 3), amount=Decimal("500"), account="private",
                               remitter="代付方", note="首款")
        goods = Expense.objects.create(category="goods", settlement="cash", supplier="永兴", year=2026, month=3,
                                       description="IN BOX", amount=Decimal("80"))
        Payout.objects.create(expense=goods, paid_on=date(2026, 3, 8), amount=Decimal("80"), account="private",
                              note="现金")
        rows = self._values(self._book()["私账"])
        self.assertEqual(len(rows), 7)
        self.assertEqual(rows[3][:9], ["汇入金额", "汇入时间", "汇入名称", "支出金额", "支出时间", "供应商&名称用途",
                                       "收款人名称", "剩余金额", "备注"])
        self.assertEqual((rows[4][5], rows[4][7]), ("上年结转", 200))
        income, spend = rows[5], rows[6]
        self.assertEqual((income[0], income[2], income[3], income[7], income[8]), (500, "代付方", None, 700, "首款"))
        self.assertEqual(str(income[1])[:10], "2026-03-03")
        self.assertEqual((spend[0], spend[3], spend[5], spend[6], spend[7]), (None, 80, "货款 · IN BOX", "永兴", 620))
        self.assertEqual(str(spend[4])[:10], "2026-03-08")

    def test_unconfigured_account_has_headers_only_and_summary_cell_empty(self):
        book = self._book()
        for name in ("公账", "私账"):
            rows = self._values(book[name])
            self.assertEqual(len(rows), 4, name)
            self.assertEqual(rows[3][0], "汇入金额")
        labels = self._labels(book["汇总"])
        self.assertIsNone(labels["私账明细(余额)-(은행세부정보)："])
        self.assertIsNone(labels["公账明细(余额)-(은행세부정보)："])
        self.assertIn("余额(총계)：", labels)
        self.assertIsNone(labels["余额(총계)："])

    def test_summary_balance_total_adds_both_accounts_below_unpaid_total(self):
        s = AccountingSettings.load()
        s.public_opening, s.public_start = Decimal("1000"), date(2026, 1, 1)
        s.private_opening, s.private_start = Decimal("200"), date(2026, 1, 1)
        s.save()
        order = self._order("B-1", "900")
        Payment.objects.create(order=order, paid_on=date(2026, 3, 3), amount=Decimal("500"), account="public")
        ws = self._book()["汇总"]
        labels = self._labels(ws)
        self.assertEqual(labels["公账明细(余额)-(은행세부정보)："], 1500)
        self.assertEqual(labels["私账明细(余额)-(은행세부정보)："], 200)
        self.assertEqual(labels["余额(총계)："], 1700)
        self.assertEqual(labels["余额(총계)："], float(yearSummary(2026)["balances"]["total"]))
        right = [row[2] for row in self._values(ws)]
        self.assertEqual(right.index("余额(총계)："), right.index("未付金额：") + 1)     # 模板里紧跟在未付金额下面

    def test_summary_balance_total_counts_only_the_configured_account(self):
        s = AccountingSettings.load()
        s.private_opening, s.private_start = Decimal("200"), date(2026, 1, 1)
        s.save()
        labels = self._labels(self._book()["汇总"])
        self.assertIsNone(labels["公账明细(余额)-(은행세부정보)："])
        self.assertEqual(labels["余额(총계)："], 200)

    def test_summary_matches_page_figures(self):
        s = AccountingSettings.load()
        s.opening_loan = Decimal("300")
        s.save()
        order = self._order("S-1", "900")
        Payment.objects.create(order=order, paid_on=date(2026, 3, 3), amount=Decimal("500"))
        worker = Employee.objects.create(name="老王", group="production")
        MonthlyPay.objects.create(employee=worker, year=2026, month=2, amount=Decimal("3000"), group="production")
        Expense.objects.create(category="social", year=2026, month=2, description="s", amount=Decimal("120"))
        Expense.objects.create(category="defect", year=2026, month=2, description="d", amount=Decimal("45"))
        Expense.objects.create(category="other", year=2026, month=2, description="o", amount=Decimal("15"))
        Expense.objects.create(category="goods", settlement="cash", supplier="x", year=2026, month=2,
                               description="g", amount=Decimal("80"))
        Expense.objects.create(category="goods", settlement="monthly", supplier="y", year=2026, month=2,
                               description="m", amount=Decimal("33"))
        old = Expense.objects.create(category="rent", year=2025, month=12, description="old", amount=Decimal("500"))
        Payout.objects.create(expense=old, paid_on=date(2025, 12, 30), amount=Decimal("100"))
        labels = self._labels(self._book()["汇总"])
        data = yearSummary(2026)
        payables = data["payables"]
        unpaid = {row["key"]: float(row["unpaid"]) for row in payables["rows"]}
        self.assertEqual(labels["订单总金额(주문의 총 금액)："], 900)
        self.assertEqual(labels["订单未付金额(고객 미지급 금액)："], 400)
        self.assertEqual(labels["工资(임금)："], 3000)
        self.assertEqual(labels["公司社保(보험)："], 120)
        self.assertEqual(labels["未还借款(미지급차입금)："], 300)
        self.assertEqual(labels["月结款(월말 결제)："], unpaid["goods_monthly"])
        self.assertEqual(labels["物料需付(현금자재)："], unpaid["goods_cash"])
        self.assertEqual(labels["工资未付(월급)："], 3000)
        self.assertEqual(labels["公司社保未付："], 120)
        self.assertEqual(labels["不良替换未付："], 45)
        self.assertEqual(labels["其他未付："], 15)
        self.assertEqual(labels["以前年度结转未付："], 400)
        self.assertEqual(labels["未付金额："], float(payables["unpaid_total"]))
        parts = [labels[k] for k in (
            "未还借款(미지급차입금)：", "月结款(월말 결제)：", "物料需付(현금자재)：", "工资未付(월급)：", "公司社保未付：",
            "房租未付：", "伙食费未付：", "样品费未付：", "不良替换未付：", "其他未付：", "以前年度结转未付：")]
        self.assertAlmostEqual(sum(parts), labels["未付金额："])

    def test_no_formula_cells(self):
        order = self._order("F-1", "100")
        OrderLedger.objects.filter(order=order).update(note="=SUM(A1)")
        Payment.objects.create(order=order, paid_on=date(2026, 3, 3), amount=Decimal("5"), remitter="=cmd", note="+1")
        Expense.objects.create(category="other", year=2026, month=1, description="x", amount=Decimal("1"),
                               note="=1+1")
        book = self._book()
        seen = 0
        for ws in book.worksheets:
            for row in ws.iter_rows():
                for cell in row:
                    self.assertNotEqual(cell.data_type, "f", f"{ws.title}!{cell.coordinate}")
                    if isinstance(cell.value, str) and cell.value.startswith("="):
                        seen += 1
        self.assertGreaterEqual(seen, 3)           # 以 = 开头的文字原样保留，只是不当公式

    def test_account_sheet_ends_at_summary_balance_and_skips_future_rows(self):
        real = timezone.localdate

        def fixed(value=None, timezone=None):
            return date(2026, 6, 15) if value is None else real(value, timezone)

        s = AccountingSettings.load()
        s.public_opening, s.public_start = Decimal("1000"), date(2026, 1, 1)
        s.save()
        order = self._order("A-1", "900")
        Payment.objects.create(order=order, paid_on=date(2026, 3, 3), amount=Decimal("500"), account="public")
        CashEntry.objects.create(account="public", direction="out", entry_on=date(2026, 6, 15), amount=Decimal("20"),
                                 title="当天", kind="other")
        CashEntry.objects.create(account="public", direction="in", entry_on=date(2026, 9, 1), amount=Decimal("77"),
                                 title="未来的流水", kind="other")
        with patch("django.utils.timezone.localdate", side_effect=fixed):
            book = self._book()
        rows = self._values(book["公账"])
        self.assertFalse(any("未来的流水" in [str(c) for c in r] for r in rows))
        self.assertEqual(rows[-1][7], 1480)
        self.assertEqual(self._labels(book["汇总"])["公账明细(余额)-(은행세부정보)："], rows[-1][7])

    def test_orders_grand_total_uses_outstanding_with_overpaid_order(self):
        a = self._order("V-1", "900")
        self._order("V-2", "100", start=date(2026, 4, 1))
        Payment.objects.create(order=a, paid_on=date(2026, 3, 3), amount=Decimal("1000"))   # 多付 100
        rows = self._values(self._book()["订单"])
        grand = next(r for r in rows if r[0] == "总计")
        self.assertEqual(grand[4:7], [1000, 1000, 100])
        self.assertEqual(grand[6], float(yearSummary(2026)["customer"]["outstanding"]))
