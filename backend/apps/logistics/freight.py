from decimal import Decimal, ROUND_HALF_UP

from django.core.exceptions import ValidationError

from apps.logistics.models import FreightRate

TWOPLACES = Decimal("0.01")
VOLUME_DIVISOR = Decimal("6000")
MAX_CHARGEABLE_KG = Decimal("50")


def _asDecimal(value) -> Decimal:
    if value is None:
        raise ValidationError("重量或尺寸不能为空")
    return Decimal(str(value))


def calcVolumeWeight(lengthCm, widthCm, heightCm, cartons) -> Decimal:
    length = _asDecimal(lengthCm)
    width = _asDecimal(widthCm)
    height = _asDecimal(heightCm)
    ctns = _asDecimal(cartons)
    raw = (length * width * height * ctns) / VOLUME_DIVISOR
    return raw.quantize(TWOPLACES, rounding=ROUND_HALF_UP)


def lookupAirFreightRate(chargeableWeight: Decimal, paymentType: str) -> FreightRate:
    if chargeableWeight > MAX_CHARGEABLE_KG:
        raise ValidationError("超出费率表上限 50kg")
    rate = (
        FreightRate.objects.filter(
            transport_mode=FreightRate.TransportMode.AIR,
            payment_type=paymentType,
            weight_to__gte=chargeableWeight,
        )
        .order_by("weight_to")
        .first()
    )
    if rate is None:
        raise ValidationError("未找到匹配的空运费率档")
    return rate


def calcAirFreight(
    actualWeightKg,
    lengthCm,
    widthCm,
    heightCm,
    cartons,
    paymentType: str,
) -> dict:
    """
    Mirror Excel calculator without the prepaid <=1kg hardcoded 21000 bug.
    Tier lookup: smallest weight_to >= chargeable weight.
    """
    actual = _asDecimal(actualWeightKg)
    if actual < 0:
        raise ValidationError("实重不能为负")
    volume = calcVolumeWeight(lengthCm, widthCm, heightCm, cartons)
    chargeable = max(actual, volume)
    rate = lookupAirFreightRate(chargeable, paymentType)
    basis = "actual" if actual >= volume else "volume"
    return {
        "actual_weight": actual.quantize(TWOPLACES, rounding=ROUND_HALF_UP),
        "volume_weight": volume,
        "chargeable_weight": chargeable.quantize(TWOPLACES, rounding=ROUND_HALF_UP),
        "freight_amount": rate.amount,
        "freight_currency": rate.currency,
        "freight_basis": basis,
        "payment_type": paymentType,
        "weight_to": rate.weight_to,
    }


def deriveItemFields(item_data: dict) -> dict:
    """Compute cartons / weights / cbm / amount from PACK-style formulas."""
    data = dict(item_data)
    qty = data.get("quantity")
    qty_per = data.get("qty_per_carton")
    if qty is not None and qty_per not in (None, "", 0, Decimal("0")):
        q = Decimal(str(qty))
        p = Decimal(str(qty_per))
        if p > 0:
            cartons = (q / p).quantize(TWOPLACES, rounding=ROUND_HALF_UP)
            data["cartons"] = cartons
    cartons = data.get("cartons")
    gpc = data.get("gross_per_carton")
    if cartons is not None and gpc is not None:
        data["gross_weight"] = (
            Decimal(str(cartons)) * Decimal(str(gpc))
        ).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    npc = data.get("net_per_carton")
    if cartons is not None and npc is not None:
        data["net_weight"] = (
            Decimal(str(cartons)) * Decimal(str(npc))
        ).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    length = data.get("length_cm")
    width = data.get("width_cm")
    height = data.get("height_cm")
    if cartons is not None and None not in (length, width, height):
        cbm_per = (
            Decimal(str(length)) * Decimal(str(width)) * Decimal(str(height)) / Decimal("1000000")
        ).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
        data["cbm_per_carton"] = cbm_per
        data["cbm"] = (cbm_per * Decimal(str(cartons))).quantize(
            Decimal("0.000001"), rounding=ROUND_HALF_UP
        )
    unit_price = data.get("unit_price")
    if qty is not None and unit_price is not None:
        data["amount"] = (
            Decimal(str(qty)) * Decimal(str(unit_price))
        ).quantize(TWOPLACES, rounding=ROUND_HALF_UP)
    return data
