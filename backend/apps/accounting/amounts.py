from decimal import Decimal

from apps.proformas.serializers import computeSummary


def money(value) -> str | None:
    return None if value is None else f"{value:.2f}"


def piAmount(order) -> tuple[Decimal | None, str]:
    """最新的已确认 PI（有明细）优先，其次最新草稿；不含运费。"""
    withItems = sorted(
        (pi for pi in order.proforma_invoices.all() if pi.items.all()),
        key=lambda pi: pi.id,
        reverse=True,
    )
    confirmed = next((pi for pi in withItems if pi.status == "confirmed"), None)
    chosen = confirmed or (withItems[0] if withItems else None)
    if chosen is None:
        return None, ""
    return Decimal(computeSummary(chosen)["total"]), "confirmed" if confirmed else "draft"


def orderAmount(order) -> tuple[Decimal | None, str]:
    """返回 (金额, 来源)；来源为 manual / pi / pi_draft / 空。"""
    ledger = getattr(order, "ledger", None)
    if ledger is not None and ledger.amount_override is not None:
        return ledger.amount_override, "manual"
    value, kind = piAmount(order)
    return value, {"confirmed": "pi", "draft": "pi_draft"}.get(kind, "")
