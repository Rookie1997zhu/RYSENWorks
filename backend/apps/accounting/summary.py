from decimal import Decimal

from django.db.models import Sum
from django.db.models.functions import ExtractMonth

from .amounts import money, orderAmount
from .ledger import ZERO, ledgerOrders
from .models import Expense, MonthlyPay, MonthlySales, Payment, ShipmentRecord


def ratio(value: Decimal) -> str:
    return f"{value.quantize(Decimal('0.0001'))}"


def monthReference(year: int, month: int) -> dict:
    """销售录入页旁的只读参考数字。"""
    orders = (
        ledgerOrders()
        .filter(ordered_on__year=year, ordered_on__month=month)
        .select_related("ledger")
        .prefetch_related("proforma_invoices__items")
    )
    amounts = [orderAmount(order)[0] for order in orders]
    received = Payment.objects.filter(paid_on__year=year, paid_on__month=month).aggregate(v=Sum("amount"))["v"]
    shipped = ShipmentRecord.objects.filter(shipped_on__year=year, shipped_on__month=month).aggregate(
        v=Sum("quantity")
    )["v"]
    record = MonthlySales.objects.filter(year=year, month=month).first()
    margin = None
    if record and record.sales_amount:
        margin = ratio((record.sales_amount - record.sales_cost) / record.sales_amount)
    return {
        "order_amount": money(sum((a for a in amounts if a is not None), ZERO)),
        "received": money(received or ZERO),
        "shipped_qty": shipped or 0,
        "gross_margin": margin,
    }


AMOUNT_KEYS = ("sales", "sales_cost", "management", "production", "labor", "rent", "sample", "defect", "other",
               "total_cost", "profit")


def _yearData(year: int) -> list[dict]:
    months = [{key: ZERO for key in AMOUNT_KEYS} | {"month": m, "has_sales": False} for m in range(1, 13)]
    for record in MonthlySales.objects.filter(year=year):
        row = months[record.month - 1]
        row.update(sales=record.sales_amount, sales_cost=record.sales_cost, has_sales=True)
    for item in MonthlyPay.objects.filter(year=year).values("month", "group").annotate(v=Sum("amount")):
        months[item["month"] - 1][item["group"]] = item["v"]
    expenses = (
        Expense.objects.filter(spent_on__year=year)
        .annotate(m=ExtractMonth("spent_on"))
        .values("m", "category")
        .annotate(v=Sum("amount"))
        .order_by()
    )
    for item in expenses:
        months[item["m"] - 1][item["category"]] = item["v"]
    for row in months:
        row["labor"] = row["management"] + row["production"]
        row["total_cost"] = sum((row[k] for k in ("sales_cost", "labor", "rent", "sample", "defect", "other")), ZERO)
        row["profit"] = row["sales"] - row["total_cost"]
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
    }
