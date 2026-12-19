from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Prefetch, Sum

from apps.boms.models import BomItem
from apps.boms.serializers import computeSummary

from .amounts import money, orderAmount
from .ledger import ZERO, ledgerOrders
from .models import Payment

CENT = Decimal("0.01")
RATIO = Decimal("0.0001")


def _usableBom(bom, order):
    items = list(bom.items.all())
    quantity = bom.plan_quantity or order.quantity
    if not items or not quantity:
        return None
    unit = Decimal(str(computeSummary(bom)["mc"]))
    if unit <= 0:
        return None
    return bom, unit, quantity, items


def bomCost(order) -> dict | None:
    """订单 BOM 算出的成本：已确认的最新一张优先，没有则取最新草稿；不可用的 BOM 跳过。"""
    usable = [
        found
        for bom in sorted(order.boms.all(), key=lambda b: b.id, reverse=True)
        if (found := _usableBom(bom, order))
    ]
    if not usable:
        return None
    bom, unit, quantity, items = next((u for u in usable if u[0].status == "confirmed"), usable[0])
    return {
        "cost": (unit * quantity).quantize(CENT, ROUND_HALF_UP),
        "unit": unit,
        "quantity": quantity,
        "draft": bom.status != "confirmed",
        "price_missing": any(item.price_missing for item in items),
    }


def orderCost(order) -> tuple[Decimal | None, str, dict | None]:
    """返回 (成本, 来源, BOM 信息)；来源为 manual / bom / bom_draft / 空。手填 0 也是有效值。"""
    bom = bomCost(order)
    ledger = getattr(order, "ledger", None)
    if ledger is not None and ledger.cost_override is not None:
        return ledger.cost_override, "manual", bom
    if bom is None:
        return None, "", None
    return bom["cost"], "bom_draft" if bom["draft"] else "bom", bom


def _costCounts(amount, cost) -> bool:
    """订单还没有金额时，它的成本先不计入合计，金额补上后再算；金额填 0 是有效值，成本照算。"""
    return cost is not None and amount is not None


def _ratio(profit, sales) -> Decimal | None:
    if profit is None or not sales:
        return None
    return (profit / sales).quantize(RATIO, ROUND_HALF_UP)


def _ratioText(value):
    return None if value is None else f"{value}"


def _bomPublic(bom):
    if bom is None:
        return None
    return {key: (str(value) if isinstance(value, Decimal) else value) for key, value in bom.items()}


def _salesOrders():
    # BOM 明细只取 bomCost / computeSummary 用到的字段，不带大文本列
    items = Prefetch("boms__items", queryset=BomItem.objects.only("id", "bom", "amount", "price_missing"))
    return ledgerOrders().select_related("customer", "ledger").prefetch_related("proforma_invoices__items", items)


def _orderRow(order):
    amount, amountSource = orderAmount(order)
    cost, costSource, bom = orderCost(order)
    profit = None if amount is None or cost is None else amount - cost
    return {
        "order_id": order.id,
        "order_no": order.order_no,
        "customer_name": order.customer.name if order.customer_id else "",
        "name": order.name,
        "quantity": order.quantity,
        "amount": money(amount),
        "amount_source": amountSource,
        "cost": money(cost),
        "cost_source": costSource,
        "bom": _bomPublic(bom),
        "has_bom": bool(order.boms.all()),       # 有 BOM 但算不出（缺数量等）时区别于“没有 BOM”
        "profit": money(profit),
        "margin": _ratioText(_ratio(profit, amount)),
        "_amount": amount,
        "_cost": cost,
    }


def monthSales(year: int, month: int) -> dict:
    orders = _salesOrders().filter(ordered_on__year=year, ordered_on__month=month).order_by("ordered_on", "id")
    rows = [_orderRow(order) for order in orders]
    sales = sum((r["_amount"] for r in rows if r["_amount"] is not None), ZERO)
    cost = sum((r["_cost"] for r in rows if _costCounts(r["_amount"], r["_cost"])), ZERO)
    missing = [r for r in rows if r["_cost"] is None]
    held = [r for r in rows if r["_cost"] is not None and r["_amount"] is None]
    profit = sales - cost
    received = Payment.objects.filter(paid_on__year=year, paid_on__month=month).aggregate(v=Sum("amount"))["v"]
    return {
        "orders": [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows],
        "totals": {
            "sales": money(sales),
            "cost": money(cost),
            "profit": money(profit),
            "margin": _ratioText(_ratio(profit, sales)),
            "missing_count": len(missing),
            "missing_sales": money(sum((r["_amount"] for r in missing if r["_amount"] is not None), ZERO)),
            "held_count": len(held),
            "held_cost": money(sum((r["_cost"] for r in held), ZERO)),
        },
        "received": money(received or ZERO),
    }


def yearSalesByMonth(year: int) -> list[dict]:
    months = [{"sales": ZERO, "cost": ZERO, "has_sales": False} for _ in range(12)]
    for order in _salesOrders().filter(ordered_on__year=year):
        amount = orderAmount(order)[0]
        cost = orderCost(order)[0]
        row = months[order.ordered_on.month - 1]
        if amount is not None:
            row["sales"] += amount
            row["has_sales"] = True
        if _costCounts(amount, cost):
            row["cost"] += cost
    return months
