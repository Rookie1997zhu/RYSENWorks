"""公账、私账的资金流水：不落库，由订单收款、付款记录和手动流水实时拼出。"""

from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Sum
from django.utils import timezone

from .amounts import money
from .models import Account, AccountingSettings, CashEntry, Payment, Payout

ZERO = Decimal("0")
ACCOUNTS = tuple(value for value, _ in Account.choices)


def asOf(year: int) -> date:
    """合计页余额和借款的截止日：今年或更晚取今天，往年取该年年末。"""
    today = timezone.localdate()
    return today if year >= today.year else date(year, 12, 31)


def accountSetup(settings, account: str) -> tuple[date | None, Decimal]:
    return getattr(settings, f"{account}_start"), getattr(settings, f"{account}_opening")


def _sum(queryset) -> Decimal:
    return queryset.aggregate(v=Sum("amount"))["v"] or ZERO


def balances(on: date) -> dict:
    """截至 on（含）每个账户的余额；没设起算日期的账户为 None，合计只加已设置的。"""
    settings = AccountingSettings.load()
    result = {}
    for account in ACCOUNTS:
        start, opening = accountSetup(settings, account)
        if start is None:
            result[account] = None
            continue
        dated = {"paid_on__gte": start, "paid_on__lte": on}
        entries = CashEntry.objects.filter(account=account, entry_on__gte=start, entry_on__lte=on)
        received = _sum(Payment.objects.filter(account=account, **dated)) + _sum(entries.filter(direction="in"))
        spent = _sum(Payout.objects.filter(account=account, **dated)) + _sum(entries.filter(direction="out"))
        result[account] = opening + received - spent
    configured = [value for value in result.values() if value is not None]
    result["total"] = sum(configured, ZERO) if configured else None
    return result


def loanOutstanding(on: date) -> Decimal:
    entries = CashEntry.objects.filter(entry_on__lte=on)
    return (
        AccountingSettings.load().opening_loan
        + _sum(entries.filter(kind=CashEntry.Kind.LOAN_IN))
        - _sum(entries.filter(kind=CashEntry.Kind.LOAN_OUT))
    )


def receiptTitle(payment) -> str:
    return payment.remitter or payment.order.customer.name


def payoutTitle(payout) -> tuple[str, str]:
    """(标题, 收款方)；货款的收款方取费用上的供应商。"""
    if payout.expense_id is None:
        return f"工资 · {payout.wage_month}月", ""
    expense = payout.expense
    payee = expense.supplier if expense.category == "goods" else ""
    return f"{expense.get_category_display()} · {expense.description}", payee


def _row(source, direction, day, amount, title, created, pk, **extra) -> dict:
    return {
        "source": source, "direction": direction, "date": day, "amount": amount, "title": title,
        "payee": "", "note": "", "kind": "", "entry_id": None, "link": None,
        "_order": (day, created, pk), **extra,
    }


def _receiptRows(account, start, end):
    payments = Payment.objects.filter(account=account, paid_on__gte=start, paid_on__lte=end).select_related(
        "order__customer"
    )
    for p in payments:
        yield _row("receipt", "in", p.paid_on, p.amount, receiptTitle(p), p.created_at, p.pk,
                   note=p.note, link={"order_id": p.order_id})


def _payoutRows(account, start, end):
    payouts = Payout.objects.filter(account=account, paid_on__gte=start, paid_on__lte=end).select_related("expense")
    for p in payouts:
        title, payee = payoutTitle(p)
        if p.expense_id is None:
            source, link = "wage", {"year": p.wage_year, "month": p.wage_month, "tab": "payroll"}
        else:
            source = "payout"
            link = {"year": p.expense.year, "month": p.expense.month, "tab": p.expense.category}
        yield _row(source, "out", p.paid_on, p.amount, title, p.created_at, p.pk, payee=payee, note=p.note, link=link)


def _manualRows(account, start, end):
    for e in CashEntry.objects.filter(account=account, entry_on__gte=start, entry_on__lte=end):
        yield _row("manual", e.direction, e.entry_on, e.amount, e.title, e.created_at, e.pk,
                   payee=e.payee, note=e.note, kind=e.kind, entry_id=e.pk)


def _withBalance(rows, opening) -> list[dict]:
    """按日期、创建时间、id 排序并累计余额。"""
    balance = opening
    for row in sorted(rows, key=lambda r: r["_order"]):
        balance += row["amount"] if row["direction"] == "in" else -row["amount"]
        row["balance"] = balance
    return sorted(rows, key=lambda r: r["_order"])


def _public(row) -> dict:
    out = {key: value for key, value in row.items() if key != "_order"}
    out.update(date=row["date"].isoformat(), amount=money(row["amount"]), balance=money(row["balance"]))
    return out


def accountRows(account: str, year: int, month: int | None = None) -> dict:
    label = "month" if month else "year"
    first = date(year, month or 1, 1)
    end = (date(year + 1, 1, 1) if not month or month == 12 else date(year, month + 1, 1)) - timedelta(days=1)
    settings = AccountingSettings.load()
    start, opening = accountSetup(settings, account)
    if start is None:
        return {
            "configured": False, "carry": {"label": label, "balance": None}, "rows": [],
            "totals": {"in": money(ZERO), "out": money(ZERO), "closing": None}, "current_balance": None,
        }
    rows = [*_receiptRows(account, start, end), *_payoutRows(account, start, end), *_manualRows(account, start, end)]
    ordered = _withBalance(rows, opening)
    carry = opening
    listed = []
    for row in ordered:
        if row["date"] < first:
            carry = row["balance"]
        else:
            listed.append(row)
    received = sum((r["amount"] for r in listed if r["direction"] == "in"), ZERO)
    spent = sum((r["amount"] for r in listed if r["direction"] == "out"), ZERO)
    return {
        "configured": True,
        "carry": {"label": label, "balance": money(carry)},
        "rows": [_public(r) for r in listed],
        "totals": {"in": money(received), "out": money(spent), "closing": money(carry + received - spent)},
        "current_balance": money(balances(timezone.localdate())[account]),
    }


def unassigned() -> dict:
    """还没选账户的付款和收款；只看起算日期之后的，更早的当作历史数据。"""
    settings = AccountingSettings.load()
    starts = [d for d in (settings.public_start, settings.private_start) if d is not None]
    if not starts:
        return {"count": 0, "amount": money(ZERO), "items": []}
    since = min(starts)
    items = []
    for p in Payout.objects.filter(account="", paid_on__gte=since).select_related("expense"):
        items.append({"type": "payout", "id": p.pk, "date": p.paid_on, "amount": p.amount, "title": payoutTitle(p)[0]})
    receipts = Payment.objects.filter(account="", paid_on__gte=since).select_related("order__customer")
    for p in receipts:
        items.append({"type": "payment", "id": p.pk, "date": p.paid_on, "amount": p.amount, "title": receiptTitle(p)})
    items.sort(key=lambda item: (item["date"], item["type"], item["id"]))
    return {
        "count": len(items),
        "amount": money(sum((item["amount"] for item in items), ZERO)),
        "items": [{**item, "date": item["date"].isoformat(), "amount": money(item["amount"])} for item in items],
    }
