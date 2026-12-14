from decimal import Decimal

from django.db.models import Count
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone

from apps.orders.models import Order
from apps.orders.services import excludeSampleOrders

from .amounts import money, orderAmount
from .models import AccountingAttachment, OrderLedger

ZERO = Decimal("0")


def ledgerOrders():
    """台账口径的订单：不含样品单，带下单日期 ordered_on。"""
    return excludeSampleOrders(Order.objects.all()).annotate(
        ordered_on=Coalesce("start_date", TruncDate("created_at"))
    )


def orderDate(order):
    return order.start_date or timezone.localdate(order.created_at)


def _orderVouchers(orderIds):
    return AccountingAttachment.objects.filter(owner_type=AccountingAttachment.Owner.ORDER, owner_id__in=orderIds)


def hasPaymentRecords(order) -> bool:
    """有已付金额或汇款凭证。"""
    paid = OrderLedger.objects.filter(order=order, paid_amount__gt=0).exists()
    return paid or _orderVouchers([order.id]).exists()


def _sum(rows, key):
    return sum((row[key] for row in rows if row[key] is not None), ZERO)


def _row(order, voucherCounts, coverUrl):
    amount, source = orderAmount(order)
    ledger = getattr(order, "ledger", None)
    settled = bool(ledger and ledger.settled)
    paid = ledger.paid_amount if ledger else None
    covered = amount is not None and paid is not None and paid >= amount
    return {
        "order_id": order.id,
        "order_no": order.order_no,
        "order_date": orderDate(order).isoformat(),
        "customer_name": order.customer.name if order.customer_id else "",
        "name": order.name,
        "cover_image_url": coverUrl(order),
        "amount": amount,
        "amount_source": source,
        "paid": paid,
        "paid_on": ledger.paid_on.isoformat() if ledger and ledger.paid_on else None,
        "balance": None if amount is None or settled else amount - (paid or ZERO),
        "settled": settled,
        "pay_status": "paid" if settled or covered else "unpaid",
        "note": ledger.note if ledger else "",
        "voucher_count": voucherCounts.get(order.id, 0),
    }


def _subtotal(rows):
    return {
        "count": len(rows),
        "amount": money(_sum(rows, "amount")),
        "paid": money(_sum(rows, "paid")),
        "balance": money(_sum(rows, "balance")),
    }


def _publicRow(row):
    return {**row, "amount": money(row["amount"]), "paid": money(row["paid"]), "balance": money(row["balance"])}


def buildLedger(year_from: int, year_to: int, customer_id: int | None = None, coverUrl=lambda order: None) -> dict:
    qs = (
        ledgerOrders()
        .filter(ordered_on__year__gte=year_from, ordered_on__year__lte=year_to)
        .select_related("customer", "ledger")
        .prefetch_related("proforma_invoices__items")
        .order_by("customer__name", "customer_id", "ordered_on", "id")
    )
    if customer_id:
        qs = qs.filter(customer_id=customer_id)
    orders = list(qs)
    counts = _orderVouchers([o.id for o in orders]).values("owner_id").annotate(n=Count("id")).order_by()
    voucherCounts = {item["owner_id"]: item["n"] for item in counts}

    groups = {}
    for order in orders:
        row = _row(order, voucherCounts, coverUrl)
        group = groups.setdefault(
            order.customer_id, {"customer_id": order.customer_id, "customer_name": row["customer_name"], "rows": []}
        )
        group["rows"].append(row)

    rows = [row for group in groups.values() for row in group["rows"]]
    balances = [r["balance"] for r in rows if r["balance"] is not None]
    sub = _subtotal(rows)
    totals = {
        "count": sub["count"],
        "balance": sub["balance"],
        "order_amount": sub["amount"],
        "received": sub["paid"],
        "outstanding": money(sum((b for b in balances if b > 0), ZERO)),
        "overpaid": money(-sum((b for b in balances if b < 0), ZERO)),
    }
    return {
        "groups": [
            {**g, "subtotal": _subtotal(g["rows"]), "rows": [_publicRow(r) for r in g["rows"]]}
            for g in groups.values()
        ],
        "totals": totals,
    }
