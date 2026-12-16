from decimal import Decimal

from django.db.models import Count, Max
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone

from apps.orders.models import Order, OrderStageTransition
from apps.orders.services import excludeSampleOrders

from .amounts import money, orderAmount
from .models import AccountingAttachment, Payment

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
    """有付款记录或汇款凭证。"""
    return Payment.objects.filter(order=order).exists() or _orderVouchers([order.id]).exists()


def _completedDates(orders):
    """处于“完成”阶段的订单 → 最近一次点完成的日期。回档过的不算。"""
    ids = [o.id for o in orders if o.current_stage == Order.Stage.DONE]
    rows = (
        OrderStageTransition.objects.filter(order_id__in=ids, to_stage=Order.Stage.DONE)
        .values("order_id")
        .annotate(at=Max("created_at"))
        .order_by()
    )
    return {row["order_id"]: timezone.localdate(row["at"]) for row in rows}


def _sum(rows, key):
    return sum((row[key] for row in rows if row[key] is not None), ZERO)


def _payStatus(amount, paid, settled):
    if settled or (amount is not None and paid is not None and paid >= amount):
        return "paid"
    return "partial" if paid else "unpaid"


def _row(order, voucherCounts, completed, coverUrl):
    amount, source = orderAmount(order)
    ledger = getattr(order, "ledger", None)
    settled = bool(ledger and ledger.settled)
    payments = list(order.payments.all())
    paid = sum((p.amount for p in payments), ZERO) if payments else None
    lastPaid = max((p.paid_on for p in payments if p.paid_on), default=None)
    manualShipped = ledger.shipped_on if ledger else None
    shipped = manualShipped or completed.get(order.id)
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
        "paid_on": lastPaid.isoformat() if lastPaid else None,
        "payment_count": len(payments),
        "shipped_qty": order.quantity,
        "shipped_on": shipped.isoformat() if shipped else None,
        "shipped_source": "manual" if manualShipped else "auto" if shipped else None,
        "balance": None if amount is None or settled else amount - (paid or ZERO),
        "settled": settled,
        "pay_status": _payStatus(amount, paid, settled),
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
        .prefetch_related("proforma_invoices__items", "payments")
        .order_by("customer__name", "customer_id", "ordered_on", "id")
    )
    if customer_id:
        qs = qs.filter(customer_id=customer_id)
    orders = list(qs)
    counts = _orderVouchers([o.id for o in orders]).values("owner_id").annotate(n=Count("id")).order_by()
    voucherCounts = {item["owner_id"]: item["n"] for item in counts}

    completed = _completedDates(orders)

    groups = {}
    for order in orders:
        row = _row(order, voucherCounts, completed, coverUrl)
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
