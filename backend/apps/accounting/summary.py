from decimal import Decimal

from django.db.models import Sum

from .amounts import money
from .cashflow import asOf, balances, loanOutstanding
from .ledger import ZERO, buildLedger
from .models import Expense, MonthlyPay, Payout
from .order_costs import yearSalesByMonth


def ratio(value: Decimal) -> str:
    return f"{value.quantize(Decimal('0.0001'))}"


AMOUNT_KEYS = ("sales", "sales_cost", "management", "production", "social", "labor", "rent", "meal", "sample",
               "defect", "other", "total_cost", "profit")
PAYABLE_KEYS = ("goods", "payroll", "social", "rent", "meal", "sample", "defect", "other")
PAY_GROUPS = ("management", "production")


def _payables(year: int) -> list[dict]:
    """每月应付小结：应付 = 工资 + 当月所有费用；已付按付款记录所属月归，不看付款日期。"""
    due = [{key: ZERO for key in PAYABLE_KEYS} for _ in range(12)]
    paid = [{key: ZERO for key in PAYABLE_KEYS} for _ in range(12)]
    for item in MonthlyPay.objects.filter(year=year).values("month").annotate(v=Sum("amount")).order_by():
        due[item["month"] - 1]["payroll"] = item["v"]
    for item in Expense.objects.filter(year=year).values("month", "category").annotate(v=Sum("amount")).order_by():
        due[item["month"] - 1][item["category"]] = item["v"]
    expensePaid = (
        Payout.objects.filter(expense__year=year)
        .values("expense__month", "expense__category")
        .annotate(v=Sum("amount"))
        .order_by()
    )
    for item in expensePaid:
        paid[item["expense__month"] - 1][item["expense__category"]] = item["v"]
    for item in Payout.objects.filter(wage_year=year).values("wage_month").annotate(v=Sum("amount")).order_by():
        paid[item["wage_month"] - 1]["payroll"] = item["v"]
    result = []
    for d, p in zip(due, paid):
        unpaid = {key: d[key] - p[key] for key in PAYABLE_KEYS}
        result.append({
            "due": money(sum(d.values(), ZERO)),
            "paid": money(sum(p.values(), ZERO)),
            "unpaid": money(sum(unpaid.values(), ZERO)),
            "unpaid_by": {key: money(value) for key, value in unpaid.items()},
        })
    return result


PAYABLE_ROWS = ("goods_cash", "goods_monthly", "payroll", "social", "rent", "meal", "sample", "defect", "other")


def _total(queryset, field="amount") -> Decimal:
    return queryset.aggregate(v=Sum(field))["v"] or ZERO


def _payablesBlock(year: int) -> dict:
    """合计页“应付与未付”：本年各类应付、已付（按付款记录所属年）、未付，加此前各年的未付结转。"""
    amount = {key: ZERO for key in PAYABLE_ROWS}
    paid = {key: ZERO for key in PAYABLE_ROWS}

    def rowKey(category, settlement):
        if category != "goods":
            return category
        return "goods_monthly" if settlement == "monthly" else "goods_cash"

    expenses = Expense.objects.filter(year=year).values("category", "settlement").annotate(v=Sum("amount")).order_by()
    for item in expenses:
        amount[rowKey(item["category"], item["settlement"])] += item["v"]
    payouts = (
        Payout.objects.filter(expense__year=year)
        .values("expense__category", "expense__settlement")
        .annotate(v=Sum("amount"))
        .order_by()
    )
    for item in payouts:
        paid[rowKey(item["expense__category"], item["expense__settlement"])] += item["v"]
    amount["payroll"] = _total(MonthlyPay.objects.filter(year=year))
    paid["payroll"] = _total(Payout.objects.filter(wage_year=year))

    carried = (
        _total(Expense.objects.filter(year__lt=year))
        - _total(Payout.objects.filter(expense__year__lt=year))
        + _total(MonthlyPay.objects.filter(year__lt=year))
        - _total(Payout.objects.filter(wage_year__lt=year))
    )
    unpaid = {key: amount[key] - paid[key] for key in PAYABLE_ROWS}
    loan = loanOutstanding(asOf(year))
    return {
        "rows": [
            {"key": key, "amount": money(amount[key]), "paid": money(paid[key]), "unpaid": money(unpaid[key])}
            for key in PAYABLE_ROWS
        ],
        "carried_unpaid": money(carried),
        "loan_outstanding": money(loan),
        "unpaid_total": money(sum(unpaid.values(), ZERO) + carried + loan),
    }


def _balancesBlock(year: int) -> dict:
    on = asOf(year)
    return {**{key: money(value) for key, value in balances(on).items()}, "as_of": on.isoformat()}


def _customerBlock(year: int) -> dict:
    totals = buildLedger(year, year)["totals"]
    return {key: totals[key] for key in ("order_amount", "received", "outstanding")}


def _yearData(year: int) -> list[dict]:
    months = [{key: ZERO for key in AMOUNT_KEYS} | {"month": m, "has_sales": False} for m in range(1, 13)]
    for row, sales in zip(months, yearSalesByMonth(year)):
        row.update(sales=sales["sales"], sales_cost=sales["cost"], has_sales=sales["has_sales"])
    for item in MonthlyPay.objects.filter(year=year, group__in=PAY_GROUPS).values("month", "group").annotate(
        v=Sum("amount")
    ).order_by():
        months[item["month"] - 1][item["group"]] = item["v"]
    expenses = (
        Expense.objects.filter(year=year)
        .exclude(category="goods")
        .values("month", "category")
        .annotate(v=Sum("amount"))
        .order_by()
    )
    for item in expenses:
        months[item["month"] - 1][item["category"]] = item["v"]
    for row, payable in zip(months, _payables(year)):
        row["labor"] = row["management"] + row["production"] + row["social"]
        row["total_cost"] = row["sales_cost"] + row["labor"] + sum(
            (row[k] for k in ("rent", "meal", "sample", "defect", "other")), ZERO
        )
        row["profit"] = row["sales"] - row["total_cost"]
        row["payable"] = payable
    return months


def _totals(months):
    return {key: sum((row[key] for row in months), ZERO) for key in AMOUNT_KEYS}


def _public(row):
    return {key: money(value) if key in AMOUNT_KEYS else value for key, value in row.items()}


def yearSummary(year: int) -> dict:
    current, previous = _yearData(year), _yearData(year - 1)
    comparable = [i for i, row in enumerate(current) if row["has_sales"]]
    yoy = {}
    for key in ("sales", "profit"):
        now = sum((current[i][key] for i in comparable), ZERO)
        before = sum((previous[i][key] for i in comparable), ZERO)
        yoy[key] = ratio((now - before) / abs(before)) if before else None
    return {
        "year": year,
        "months": [_public(row) for row in current],
        "totals": _public(_totals(current)),
        "previous": {"months": [_public(row) for row in previous], "totals": _public(_totals(previous))},
        "yoy": yoy,
        "customer": _customerBlock(year),
        "payables": _payablesBlock(year),
        "balances": _balancesBlock(year),
    }
