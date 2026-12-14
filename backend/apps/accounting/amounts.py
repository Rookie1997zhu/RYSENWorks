from decimal import Decimal

from apps.proformas.serializers import computeSummary


ZERO = Decimal("0")


def money(value) -> str | None:
    return None if value is None else f"{value:.2f}"


def piAmount(order) -> tuple[Decimal | None, str]:
    """最新的已确认 PI 优先，其次最新草稿；不含运费。合计为 0 的 PI（无明细或未填单价）不算。"""
    priced = []
    for pi in sorted(order.proforma_invoices.all(), key=lambda pi: pi.id, reverse=True):
        total = Decimal(computeSummary(pi)["total"]) if pi.items.all() else ZERO
        if total:
            priced.append((pi.status == "confirmed", total))
    if not priced:
        return None, ""
    confirmed, total = next((item for item in priced if item[0]), priced[0])
    return total, "confirmed" if confirmed else "draft"


def orderAmount(order) -> tuple[Decimal | None, str]:
    """返回 (金额, 来源)；来源为 manual / pi / pi_draft / 空。"""
    ledger = getattr(order, "ledger", None)
    if ledger is not None and ledger.amount_override is not None:
        return ledger.amount_override, "manual"
    value, kind = piAmount(order)
    return value, {"confirmed": "pi", "draft": "pi_draft"}.get(kind, "")
