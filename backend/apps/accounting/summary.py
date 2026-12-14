from decimal import Decimal

from django.db.models import Sum

from .amounts import money, orderAmount
from .ledger import ZERO, ledgerOrders
from .models import MonthlySales, Payment, ShipmentRecord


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
