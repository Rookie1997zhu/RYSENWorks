from decimal import Decimal

from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone

from apps.orders.attention import shippingEnteredDateMap
from apps.orders.models import Order
from apps.orders.services import excludeSampleOrders

from .amounts import money, orderAmount

ZERO = Decimal("0")


def ledgerOrders():
    """台账口径的订单：不含样品单，带下单日期 ordered_on。"""
    return excludeSampleOrders(Order.objects.all()).annotate(
        ordered_on=Coalesce("start_date", TruncDate("created_at"))
    )


def orderDate(order):
    return order.start_date or timezone.localdate(order.created_at)


def _sum(rows, key):
    return sum((row[key] for row in rows if row[key] is not None), ZERO)


def _row(order, stageDates, coverUrl):
    amount, source = orderAmount(order)
    ledger = getattr(order, "ledger", None)
    settled = bool(ledger and ledger.settled)
    payments = list(order.payments.all())
    paid = sum((p.amount for p in payments), ZERO)
    shipments = list(order.shipment_records.all())
    shipped = sum(s.quantity for s in shipments)
    quantity = order.quantity or 0
    return {
        "order_id": order.id,
        "order_no": order.order_no,
        "order_date": orderDate(order).isoformat(),
        "customer_name": order.customer.name if order.customer_id else "",
        "name": order.name,
        "cover_image_url": coverUrl(order),
        "quantity": quantity,
        "amount": amount,
        "amount_source": source,
        "paid": paid,
        "balance": None if amount is None or settled else amount - paid,
        "settled": settled,
        "paid_on": max(p.paid_on for p in payments).isoformat() if payments else None,
        "shipments": [
            {"id": s.id, "shipped_on": s.shipped_on.isoformat(), "quantity": s.quantity} for s in shipments
        ],
        "stage_shipped_on": (
            stageDates[order.id].isoformat() if not shipments and order.id in stageDates else None
        ),
        "shipped_qty": shipped,
        "unshipped_qty": quantity - shipped,
        "delivery_date": order.delivery_date.isoformat() if order.delivery_date else None,
        "note": ledger.note if ledger else "",
        "payment_count": len(payments),
    }


def _subtotal(rows):
    return {
        "count": len(rows),
        "quantity": sum(r["quantity"] for r in rows),
        "shipped_qty": sum(r["shipped_qty"] for r in rows),
        "unshipped_qty": sum(r["unshipped_qty"] for r in rows),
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
        .prefetch_related("payments", "shipment_records", "proforma_invoices__items")
        .order_by("customer__name", "customer_id", "ordered_on", "id")
    )
    if customer_id:
        qs = qs.filter(customer_id=customer_id)
    orders = list(qs)
    stageDates = shippingEnteredDateMap([o.id for o in orders])

    groups = {}
    for order in orders:
        row = _row(order, stageDates, coverUrl)
        group = groups.setdefault(
            order.customer_id, {"customer_id": order.customer_id, "customer_name": row["customer_name"], "rows": []}
        )
        group["rows"].append(row)

    rows = [row for group in groups.values() for row in group["rows"]]
    balances = [r["balance"] for r in rows if r["balance"] is not None]
    sub = _subtotal(rows)
    totals = {
        "count": sub["count"],
        "quantity": sub["quantity"],
        "shipped_qty": sub["shipped_qty"],
        "unshipped_qty": sub["unshipped_qty"],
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
