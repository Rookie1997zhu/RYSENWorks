from decimal import Decimal

from .amounts import money
from .models import Expense, MonthlyPay, Payout

ZERO = Decimal("0")
EXPENSE_FIELDS = ("id", "category", "year", "month", "description", "supplier", "settlement", "note")


def paidByExpense(expenseIds) -> dict:
    """每条费用的已付合计；一次查询取出全部付款记录。paid_on、account 取最近一笔。"""
    result = {}
    rows = (
        Payout.objects.filter(expense_id__in=list(expenseIds))
        .order_by("paid_on", "id")
        .values("expense_id", "paid_on", "amount", "account")
    )
    for row in rows:
        entry = result.setdefault(row["expense_id"], {"paid": ZERO, "paid_on": None, "count": 0, "account": ""})
        entry["paid"] += row["amount"]
        entry["paid_on"] = row["paid_on"]
        entry["account"] = row["account"]
        entry["count"] += 1
    return result


def expensePaid(expenseId, excludePayoutId=None) -> Decimal:
    qs = Payout.objects.filter(expense_id=expenseId)
    if excludePayoutId is not None:
        qs = qs.exclude(pk=excludePayoutId)
    return sum((p.amount for p in qs), ZERO)


def expenseRows(year: int, month: int | None, category: str | None) -> dict:
    qs = Expense.objects.filter(year=year)
    if month:
        qs = qs.filter(month=month)
    if category:
        qs = qs.filter(category=category)
    expenses = list(qs)
    paidMap = paidByExpense([e.id for e in expenses])
    items = []
    totals = {"amount": ZERO, "paid": ZERO, "unpaid": ZERO}
    for expense in expenses:
        info = paidMap.get(expense.id, {"paid": ZERO, "paid_on": None, "count": 0, "account": ""})
        unpaid = expense.amount - info["paid"]
        item = {name: getattr(expense, name) for name in EXPENSE_FIELDS}
        item.update(
            amount=money(expense.amount),
            paid=money(info["paid"]),
            unpaid=money(unpaid),
            paid_on=info["paid_on"].isoformat() if info["paid_on"] else None,
            payout_count=info["count"],
            account=info["account"],
        )
        items.append(item)
        totals["amount"] += expense.amount
        totals["paid"] += info["paid"]
        totals["unpaid"] += unpaid
    return {"items": items, "totals": {key: money(value) for key, value in totals.items()}}


def wageDue(year: int, month: int) -> Decimal:
    return sum((p.amount for p in MonthlyPay.objects.filter(year=year, month=month)), ZERO)


def wagePaid(year: int, month: int, excludePayoutId=None) -> Decimal:
    qs = Payout.objects.filter(wage_year=year, wage_month=month)
    if excludePayoutId is not None:
        qs = qs.exclude(pk=excludePayoutId)
    return sum((p.amount for p in qs), ZERO)


def overLimit(limit: Decimal, others_paid: Decimal, amount: Decimal) -> bool:
    return others_paid + amount > limit
