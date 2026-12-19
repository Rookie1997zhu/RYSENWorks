"""按《财务报表(NEW)》的格式导出一年的会计数据：13 张表，单元格只写数值和日期，不写公式。

数字一律取自 yearSummary / buildLedger / cashflow，不另算一遍，保证文件和合计页对得上。
"""

import io
from datetime import date
from decimal import Decimal

from django.db.models import Sum
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, Side
from openpyxl.utils import get_column_letter

from .cashflow import accountRows, asOf
from .export import ACCENT, BORDER, HEAD_FILL, MONEY_FORMAT, SUB_FILL, TOTAL_FILL, _day, _number, _text
from .ledger import buildLedger
from .models import Expense, MonthlyPay, Payment, Payout
from .payouts import paidByExpense
from .summary import yearSummary

ZERO = Decimal("0")
SHEETS = ["汇总", "私账", "公账", "银行进账明细", "月结款", "订单", "工资", "社保", "房租水电", "伙食费", "样品费", "不良替换", "其他"]

# 七张费用表：表名 → (标题，费用类别；工资为 None)
EXPENSE_SHEETS = {
    "工资": ("{year}年度工资", None),
    "社保": ("{year}年社保费用", "social"),
    "房租水电": ("{year}年房租水电", "rent"),
    "伙食费": ("{year}年伙食费 (식사비용)", "meal"),
    "样品费": ("{year}年样品费(샘플비용)", "sample"),
    "不良替换": ("{year}年不良替换", "defect"),
    "其他": ("{year}年其他费用", "other"),
}
EXPENSE_HEADERS = ["序号", "月份", "金额", "已付", "未付", "付款时间", "备注"]
MONTHLY_TITLE = "月 结 货 款"
MONTHLY_HEADERS = ["供应商", "金额", "月份", "备注"]
BANK_TITLE = "{year}年银行卡进帐明细"
BANK_HEADERS = ["汇入日期", "凭证号", "汇入名称", "客户名称", "汇入金额", "备注"]
ORDER_TITLE = "{year}年度订单"
ORDER_HEADERS = [
    "订单编号\n(Order No)", "客户名称\n(Customer)", "品名\n(Description)", "数量\n(Q,Ty)",
    "订单金额\n(order amount)", "已付金额\n（amount paid）", "未付金额\n(Unpaid amount)",
    "付款日期\n（Pay Date）", "交期\n（Export Date）", "备注\n(Note)",
]
ACCOUNT_TITLE = "{year}年{name}进出明细"
ACCOUNT_HEADERS = ["汇入金额", "汇入时间", "汇入名称", "支出金额", "支出时间", "{what}", "收款人名称", "剩余金额", "备注"]
ACCOUNT_SHEETS = {"私账": ("private", "供应商&名称用途"), "公账": ("public", "供应商名称")}
CARRY_LABEL = "上年结转"
TOTAL_LABEL = "合计"
GRAND_LABEL = "总计"
SUMMARY_TITLE = "汇总 (요약)"
LEFT_LABELS = [
    "订单总金额(주문의 총 금액)：", "订单已付金额(고객 지불금액)：", "订单未付金额(고객 미지급 금액)：", "工资(임금)：",
    "公司社保(보험)：", "房租+水电(렌탈+전기요금등)：", "伙食费(식비)：", "样品费(샘플비용)：",
    "银行进账明细(은행영수)：", "私账明细(余额)-(은행세부정보)：", "公账明细(余额)-(은행세부정보)：",
]
# 右列：(标签, 取值的键)；不良替换、其他、以前年度结转三行是在模板之外加的
RIGHT_LABELS = [
    ("未还借款(미지급차입금)：", "loan"), ("月结款(월말 결제)：", "goods_monthly"), ("物料需付(현금자재)：", "goods_cash"),
    ("工资未付(월급)：", "payroll"), ("公司社保未付：", "social"), ("房租未付：", "rent"), ("伙食费未付：", "meal"),
    ("样品费未付：", "sample"), ("不良替换未付：", "defect"), ("其他未付：", "other"),
    ("以前年度结转未付：", "carried"), ("未付金额：", "total"),
    ("余额(총계)：", "balance"),       # 公账加私账的余额，和合计页“账户余额”的合计是同一个数
]
BOLD_KEYS = {"total", "balance"}


def _put(ws, line, values, *, moneyCols=(), fill=None, bold=False, wrapCols=(), centerCols=()):
    """写一行带边框的单元格；金额列用统一的数字格式，日期写成 date。"""
    for index, value in enumerate(values, start=1):
        cell = ws.cell(line, index)
        _text(cell, value)
        cell.border = BORDER
        cell.font = Font(bold=bold, size=10, color="1B2B32")
        if fill:
            cell.fill = fill
        horizontal = "center" if index in centerCols else None
        if index in moneyCols:
            cell.number_format = MONEY_FORMAT
            horizontal = "right"
        elif isinstance(value, date):
            cell.number_format = "yyyy-mm-dd"
            horizontal = "center"
        cell.alignment = Alignment(horizontal=horizontal, vertical="center", wrap_text=index in wrapCols)


def _title(ws, text, lastCol, rows=1):
    ws.merge_cells(start_row=1, start_column=1, end_row=rows, end_column=lastCol)
    cell = ws.cell(1, 1)
    _text(cell, text)
    cell.font = Font(bold=True, size=14, color=ACCENT)
    cell.alignment = Alignment(horizontal="center", vertical="center")


def _head(ws, line, headers):
    for index, value in enumerate(headers, start=1):
        cell = ws.cell(line, index, value)
        cell.font = Font(bold=True, size=10, color="FFFFFF")
        cell.fill = HEAD_FILL
        cell.border = BORDER
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _widths(ws, widths):
    for index, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(index)].width = width


def _totalRow(ws, line, values, **kw):
    _put(ws, line, values, fill=TOTAL_FILL, bold=True, **kw)
    for index in range(1, len(values) + 1):
        ws.cell(line, index).border = Border(top=Side(style="medium", color=ACCENT), bottom=BORDER.bottom,
                                             left=BORDER.left, right=BORDER.right)


def _expenseFigures(year, category):
    """每月的 (金额, 已付, 最近付款日, 备注)；已付按付款记录所属月归，不看付款日期。"""
    due = [ZERO] * 12
    paid = [ZERO] * 12
    lastPaid = [None] * 12
    notes = [[] for _ in range(12)]
    if category is None:
        for item in MonthlyPay.objects.filter(year=year).values("month").annotate(v=Sum("amount")).order_by():
            due[item["month"] - 1] = item["v"]
        payouts = Payout.objects.filter(wage_year=year).values_list("wage_month", "amount", "paid_on")
    else:
        for expense in Expense.objects.filter(year=year, category=category):
            due[expense.month - 1] += expense.amount
            if expense.note and expense.note not in notes[expense.month - 1]:
                notes[expense.month - 1].append(expense.note)
        payouts = Payout.objects.filter(expense__year=year, expense__category=category).values_list(
            "expense__month", "amount", "paid_on"
        )
    for month, amount, paidOn in payouts:
        paid[month - 1] += amount
        if lastPaid[month - 1] is None or paidOn > lastPaid[month - 1]:
            lastPaid[month - 1] = paidOn
    return due, paid, lastPaid, ["；".join(n) or None for n in notes]


def _expenseSheet(ws, year, title, category):
    _title(ws, title.format(year=year), len(EXPENSE_HEADERS))
    _head(ws, 2, EXPENSE_HEADERS)
    due, paid, lastPaid, notes = _expenseFigures(year, category)
    for month in range(12):
        _put(ws, month + 3,
             [month + 1, month + 1, _number(due[month]), _number(paid[month]), _number(due[month] - paid[month]),
              lastPaid[month], notes[month]],
             moneyCols=(3, 4, 5), centerCols=(1, 2), wrapCols=(7,))
    _totalRow(ws, 15, [TOTAL_LABEL, None, _number(sum(due, ZERO)), _number(sum(paid, ZERO)),
                       _number(sum(due, ZERO) - sum(paid, ZERO)), None, None], moneyCols=(3, 4, 5))
    ws.freeze_panes = "A3"
    _widths(ws, [8, 8, 16, 16, 16, 14, 30])


def _monthlySheet(ws, year):
    _title(ws, MONTHLY_TITLE, len(MONTHLY_HEADERS))
    _head(ws, 2, MONTHLY_HEADERS)
    expenses = list(Expense.objects.filter(year=year, category="goods", settlement="monthly"))
    paidMap = paidByExpense([e.id for e in expenses])
    line, total = 2, ZERO
    for expense in expenses:
        unpaid = expense.amount - paidMap.get(expense.id, {"paid": ZERO})["paid"]
        if unpaid <= 0:
            continue
        line += 1
        total += unpaid
        _put(ws, line, [expense.supplier, _number(unpaid), f"{expense.month}月",
                        "；".join(p for p in (expense.description, expense.note) if p) or None],
             moneyCols=(2,), centerCols=(3,), wrapCols=(4,))
    _totalRow(ws, line + 1, [TOTAL_LABEL, _number(total), None, None], moneyCols=(2,))
    ws.freeze_panes = "A3"
    _widths(ws, [24, 16, 10, 36])


def _bankSheet(ws, year, groups) -> Decimal:
    """订单的全部收款，口径同台账的“已付”（不看收款日期落在哪一年）；返回合计。"""
    _title(ws, BANK_TITLE.format(year=year), len(BANK_HEADERS))
    _head(ws, 2, BANK_HEADERS)
    customers = {row["order_id"]: row["customer_name"] for group in groups for row in group["rows"]}
    payments = sorted(
        Payment.objects.filter(order_id__in=list(customers)),
        key=lambda p: (p.paid_on is None, p.paid_on or date.min, p.id),
    )
    line, total = 2, ZERO
    for payment in payments:
        line += 1
        total += payment.amount
        _put(ws, line, [payment.paid_on, payment.voucher_no or None, payment.remitter or None,
                        customers[payment.order_id], _number(payment.amount), payment.note or None],
             moneyCols=(5,), wrapCols=(6,))
    _totalRow(ws, line + 1, [TOTAL_LABEL, None, None, None, _number(total), None], moneyCols=(5,))
    ws.freeze_panes = "A3"
    _widths(ws, [14, 18, 24, 24, 16, 28])
    return total


def _ordersSheet(ws, year, ledger):
    _title(ws, ORDER_TITLE.format(year=year), len(ORDER_HEADERS))
    _head(ws, 2, ORDER_HEADERS)
    ws.row_dimensions[2].height = 32
    line = 2
    for group in ledger["groups"]:
        line += 1
        _put(ws, line, [group["customer_name"]] + [None] * 9, fill=SUB_FILL, bold=True)
        for row in group["rows"]:
            line += 1
            _put(ws, line,
                 [row["order_no"], row["customer_name"], row["name"], row["shipped_qty"], _number(row["amount"]),
                  _number(row["paid"]), _number(row["balance"]), _day(row["paid_on"]), _day(row["shipped_on"]),
                  row["note"] or None],
                 moneyCols=(5, 6, 7), wrapCols=(3, 10))
        line += 1
        sub = group["subtotal"]
        _totalRow(ws, line, [TOTAL_LABEL, None, None, None, _number(sub["amount"]), _number(sub["paid"]),
                             _number(sub["balance"]), None, None, None], moneyCols=(5, 6, 7))
    totals = ledger["totals"]
    _totalRow(ws, line + 1, [GRAND_LABEL, None, None, None, _number(totals["order_amount"]),
                             _number(totals["received"]), _number(totals["outstanding"]), None, None, None],
              moneyCols=(5, 6, 7))
    ws.freeze_panes = "A3"
    _widths(ws, [20, 22, 30, 10, 16, 16, 16, 14, 14, 26])


def _accountSheet(ws, year, name, account, what):
    _title(ws, ACCOUNT_TITLE.format(year=year, name=name), len(ACCOUNT_HEADERS), rows=3)
    _head(ws, 4, [h.format(what=what) for h in ACCOUNT_HEADERS])
    _widths(ws, [16, 14, 24, 16, 14, 30, 22, 16, 28])
    data = accountRows(account, year, until=asOf(year))     # 和汇总的余额截到同一天
    if not data["configured"]:
        return
    line = 5
    _put(ws, line, [None, None, None, None, None, CARRY_LABEL, None, _number(data["carry"]["balance"]), None],
         moneyCols=(8,), fill=SUB_FILL, bold=True)
    for row in data["rows"]:
        line += 1
        amount, day = _number(row["amount"]), _day(row["date"])
        if row["direction"] == "in":
            values = [amount, day, row["title"], None, None, None, None]
        else:
            values = [None, None, None, amount, day, row["title"], row["payee"] or None]
        _put(ws, line, values + [_number(row["balance"]), row["note"] or None], moneyCols=(1, 4, 8), wrapCols=(6, 9))
    ws.freeze_panes = "A5"


def _summarySheet(ws, summary, bankTotal):
    ws.merge_cells("A2:D2")
    _text(ws["A2"], SUMMARY_TITLE)
    ws["A2"].font = Font(bold=True, size=14, color=ACCENT)
    ws["A2"].alignment = Alignment(horizontal="center", vertical="center")
    for coordinate, text in (("A3", "Customer Side"), ("C3", "借款(탕)：")):
        _text(ws[coordinate], text)
        ws[coordinate].font = Font(bold=True, size=10, color=ACCENT)

    customer, totals, balances = summary["customer"], summary["totals"], summary["balances"]
    wages = Decimal(totals["management"]) + Decimal(totals["production"])
    left = [
        customer["order_amount"], customer["received"], customer["outstanding"], wages, totals["social"],
        totals["rent"], totals["meal"], totals["sample"], bankTotal, balances["private"], balances["public"],
    ]
    payables = summary["payables"]
    unpaid = {row["key"]: row["unpaid"] for row in payables["rows"]}
    right = {
        "loan": payables["loan_outstanding"], "carried": payables["carried_unpaid"],
        "total": payables["unpaid_total"], "balance": balances["total"], **unpaid,
    }
    for offset, (label, value) in enumerate(zip(LEFT_LABELS, left)):
        _put(ws, 4 + offset, [label, None if value is None else _number(value)], moneyCols=(2,))
    for offset, (label, key) in enumerate(RIGHT_LABELS):
        line = 4 + offset
        amount = None if right[key] is None else _number(right[key])     # 两个账户都没设起算日期时余额留空
        for column, value in ((3, label), (4, amount)):
            cell = ws.cell(line, column)
            _text(cell, value)
            cell.border = BORDER
            cell.font = Font(bold=key in BOLD_KEYS, size=10, color="1B2B32")
            if column == 4:
                cell.number_format = MONEY_FORMAT
                cell.alignment = Alignment(horizontal="right", vertical="center")
    _widths(ws, [38, 18, 26, 18])


def buildReportWorkbook(year: int) -> bytes:
    summary = yearSummary(year)
    ledger = buildLedger(year, year)
    wb = Workbook()
    wb.remove(wb.active)
    sheets = {name: wb.create_sheet(name) for name in SHEETS}
    for ws in sheets.values():
        ws.sheet_view.showGridLines = False

    bankTotal = _bankSheet(sheets["银行进账明细"], year, ledger["groups"])
    _summarySheet(sheets["汇总"], summary, bankTotal)
    for name, (account, what) in ACCOUNT_SHEETS.items():
        _accountSheet(sheets[name], year, name, account, what)
    _monthlySheet(sheets["月结款"], year)
    _ordersSheet(sheets["订单"], year, ledger)
    for name, (title, category) in EXPENSE_SHEETS.items():
        _expenseSheet(sheets[name], year, title, category)

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
