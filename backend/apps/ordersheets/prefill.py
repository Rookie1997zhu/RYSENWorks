"""Copy shared fields from latest Ordersheet into new PI / Shipment once."""
from __future__ import annotations

import logging
from decimal import Decimal

from django.core.files.base import ContentFile

logger = logging.getLogger(__name__)


def latestOrdersheetFor(order):
    from apps.ordersheets.models import Ordersheet

    return (
        Ordersheet.objects.filter(order=order, items__isnull=False)
        .prefetch_related("items", "items__image")
        .distinct()
        .order_by("-id")
        .first()
    )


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


def proformaItemsFromOrdersheet(ordersheet, proforma):
    """Return list of ProformaInvoiceItem field dicts (with image FK already created)."""
    from apps.proformas.models import ProformaImage

    items = []
    for idx, src in enumerate(ordersheet.items.all(), start=1):
        image = copyImageFile(src.image, ProformaImage, proforma=proforma)
        items.append(
            {
                "line_no": idx,
                "model_name": (src.description or "")[:200],
                "specification": (src.model_no or "")[:200],
                "quantity": src.quantity or Decimal("0"),
                "unit_price": Decimal("0"),
                "real_price": Decimal("0"),
                "image": image,
            }
        )
    return items


def shipmentItemsFromOrdersheet(ordersheet, shipment):
    """Return list of ShipmentItem field dicts (with product_photo FK already created)."""
    from apps.logistics.models import ShipmentPhoto

    items = []
    for idx, src in enumerate(ordersheet.items.all(), start=1):
        photo = copyImageFile(src.image, ShipmentPhoto, shipment=shipment)
        qty = src.quantity or Decimal("0")
        items.append(
            {
                "line_no": idx,
                "description": (src.description or "")[:300],
                "quantity": qty.quantize(Decimal("0.01")),
                "product_photo": photo,
            }
        )
    return items
