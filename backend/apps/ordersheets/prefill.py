"""Copy shared fields between Ordersheet / PI / Shipment once on create."""
from __future__ import annotations

import logging
from decimal import Decimal

from django.core.files.base import ContentFile

logger = logging.getLogger(__name__)

SOURCE_NONE = "none"
# 每种单据可以从哪些单据带出明细，按推荐顺序排列
PREFILL_SOURCES = {
    "ordersheet": ("proforma",),
    "proforma": ("ordersheet",),
    "bom": ("proforma", "ordersheet"),
    "shipment": ("ordersheet", "proforma"),
}


def readPrefillSource(data, kind: str) -> str | None:
    """Read and validate `prefill_source`; None means the caller did not choose one."""
    from rest_framework.exceptions import ValidationError

    value = str(data.get("prefill_source") or "").strip()
    if not value:
        return None
    if value != SOURCE_NONE and value not in PREFILL_SOURCES[kind]:
        raise ValidationError({"prefill_source": "不支持的来源单据"})
    return value


def _preferConfirmed(model, order):
    """Newest confirmed document that has items, otherwise the newest draft."""
    qs = (
        model.objects.filter(order=order, items__isnull=False)
        .prefetch_related("items", "items__image")
        .distinct()
        .order_by("-id")
    )
    return qs.filter(status=model.Status.CONFIRMED).first() or qs.first()


def latestOrdersheetFor(order):
    from apps.ordersheets.models import Ordersheet

    return _preferConfirmed(Ordersheet, order)


def latestProformaFor(order):
    from apps.proformas.models import ProformaInvoice

    return _preferConfirmed(ProformaInvoice, order)


def sourceDocument(order, source: str):
    if source == "ordersheet":
        return latestOrdersheetFor(order)
    if source == "proforma":
        return latestProformaFor(order)
    return None


def copyImageFile(src_image, dest_model, **owner_kwargs):
    """Create a new image row by copying bytes from src_image.file. Returns None on failure."""
    if not src_image or not getattr(src_image, "file", None):
        return None
    try:
        src_image.file.open("rb")
        data = src_image.file.read()
        src_image.file.close()
    except Exception:
        logger.warning("ordersheet prefill: read image failed", exc_info=True)
        return None
    if not data:
        return None
    name = getattr(src_image.file, "name", "") or "image.jpg"
    basename = name.rsplit("/", 1)[-1]
    width = getattr(src_image, "width", 0) or 0
    height = getattr(src_image, "height", 0) or 0
    try:
        dest = dest_model(width=width, height=height, **owner_kwargs)
        dest.file.save(basename, ContentFile(data), save=False)
        dest.save()
        return dest
    except Exception:
        logger.warning("ordersheet prefill: write image failed", exc_info=True)
        return None


def _qtyWithSpare(src) -> Decimal:
    qty = src.quantity or Decimal("0")
    spare = src.spare_quantity or Decimal("0")
    return qty + spare


def proformaItemsFromOrdersheet(ordersheet, proforma):
    """Return list of ProformaInvoiceItem field dicts (with image FK already created).

    Only maps product name, quantity(+spare), and product image. Spec is hand-filled.
    """
    from apps.proformas.models import ProformaImage

    items = []
    for idx, src in enumerate(ordersheet.items.all(), start=1):
        image = copyImageFile(src.image, ProformaImage, proforma=proforma)
        items.append(
            {
                "line_no": idx,
                "model_name": (src.description or "")[:200],
                "specification": "",
                "quantity": _qtyWithSpare(src),
                "unit_price": Decimal("0"),
                "real_price": Decimal("0"),
                "image": image,
            }
        )
    return items


def bomProductRowsFromOrdersheet(ordersheet, bom):
    """Create BOM PRODUCT row payloads from Ordersheet items (quantity includes spare)."""
    from apps.boms.models import BomImage, BomItem

    return [
        {
            "line_no": idx,
            "row_type": BomItem.RowType.PRODUCT,
            "seq_no": str(idx),
            "part_name": (src.description or "")[:200],
            "quantity": _qtyWithSpare(src),
            "image": copyImageFile(src.image, BomImage, bom=bom),
        }
        for idx, src in enumerate(ordersheet.items.all(), start=1)
    ]


def shipmentItemsFromProforma(proforma, shipment):
    """Return ShipmentItem field dicts from PI items (name / qty / image only)."""
    from apps.logistics.models import ShipmentPhoto

    return [
        {
            "line_no": idx,
            "description": (src.model_name or "")[:300],
            "quantity": (src.quantity or Decimal("0")).quantize(Decimal("0.01")),
            "product_photo": copyImageFile(src.image, ShipmentPhoto, shipment=shipment),
        }
        for idx, src in enumerate(proforma.items.all(), start=1)
    ]


def shipmentItemsFromOrdersheet(ordersheet, shipment):
    """Return list of ShipmentItem field dicts (with product_photo FK already created).

    Maps product name, quantity(+spare), product image, and HS CODE.
    """
    from apps.logistics.models import ShipmentPhoto

    items = []
    for idx, src in enumerate(ordersheet.items.all(), start=1):
        photo = copyImageFile(src.image, ShipmentPhoto, shipment=shipment)
        qty = _qtyWithSpare(src)
        items.append(
            {
                "line_no": idx,
                "description": (src.description or "")[:300],
                "quantity": qty.quantize(Decimal("0.01")),
                "hs_code": (getattr(src, "hs_code", None) or "")[:50],
                "product_photo": photo,
            }
        )
    return items


def ordersheetItemsFromProforma(proforma, ordersheet):
    """Return list of OrdersheetItem field dicts (with image FK already created).

    Maps product name, quantity, and product image. Spare/HS/spec are hand-filled.
    """
    from apps.ordersheets.models import OrdersheetImage

    items = []
    for idx, src in enumerate(proforma.items.all(), start=1):
        image = copyImageFile(src.image, OrdersheetImage, ordersheet=ordersheet)
        items.append(
            {
                "line_no": idx,
                "description": (src.model_name or "")[:300],
                "model_no": "",
                "quantity": src.quantity or Decimal("0"),
                "spare_quantity": Decimal("0"),
                "hs_code": "",
                "image": image,
            }
        )
    return items
