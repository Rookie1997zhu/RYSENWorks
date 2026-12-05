"""Create a new BOM draft from uploaded workbook bytes."""
from __future__ import annotations

import logging
from decimal import Decimal
from io import BytesIO

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction

from apps.boms.import_parser import BomImportError, parseBomWorkbook
from apps.boms.models import Bom, BomImage, BomItem
from apps.boms.serializers import compressUploadedImage, deriveAmount
from apps.boms.tasks import enqueue_bom_document_generation

logger = logging.getLogger(__name__)


def _saveImage(bom: Bom, raw: bytes, index: int) -> BomImage | None:
    if not raw:
        return None
    uploaded = SimpleUploadedFile(f"bom_import_{index}.png", raw, content_type="image/png")
    try:
        data, _ctype, width, height, ext = compressUploadedImage(uploaded)
    except Exception:
        try:
            from PIL import Image

            img = Image.open(BytesIO(raw))
            width, height = img.size
            ext = ".png" if (img.format or "").upper() == "PNG" else ".jpg"
            data = raw
        except Exception:
            logger.warning("bom import: image compress failed", exc_info=True)
            return None
    name = f"bom_{bom.id}_import_{index}{ext}"
    image = BomImage(bom=bom, width=width or 0, height=height or 0)
    image.file.save(name, ContentFile(data), save=False)
    image.save()
    return image


@transaction.atomic
def applyBomImport(*, order, file_bytes: bytes, actor) -> dict:
    parsed = parseBomWorkbook(file_bytes)
    header = parsed["header"]
    items = parsed["items"]
    warnings = list(parsed.get("warnings") or [])

    bom = Bom.objects.create(
        order=order,
        created_by=actor,
        title=header.get("title") or f"{order.order_no} Part List",
        version=header.get("version") or "V 1.0P",
        doc_date=header.get("doc_date"),
        author=header.get("author") or "",
        status=Bom.Status.DRAFT,
        generation_status=Bom.GenerationStatus.PENDING,
    )

    image_index = 0
    for idx, row in enumerate(items, start=1):
        image = None
        raw = row.get("image_bytes")
        if raw:
            image_index += 1
            image = _saveImage(bom, raw, image_index)
            if image is None:
                warnings.append(f"第 {idx} 行图片保存失败")
        row_type = row.get("row_type") or BomItem.RowType.ITEM
        quantity = row.get("quantity") or Decimal("0")
        unit_price = row.get("unit_price") or Decimal("0")
        if row_type in (BomItem.RowType.GROUP, BomItem.RowType.PRODUCT, "group", "product"):
            amount = Decimal("0")
            if row_type in (BomItem.RowType.GROUP, "group"):
                quantity = Decimal("0")
                unit_price = Decimal("0")
        else:
            amount = deriveAmount(quantity, unit_price)
        BomItem.objects.create(
            bom=bom,
            line_no=idx,
            row_type=row_type,
            seq_no=row.get("seq_no") or "",
            group_label=row.get("group_label") or "",
            level=row.get("level") or 0,
            part_name=row.get("part_name") or "",
            description=row.get("description") or "",
            ref_no=row.get("ref_no") or "",
            type1=row.get("type1") or "",
            type_note=row.get("type_note") or "",
            official_vendor=row.get("official_vendor") or "",
            quantity=quantity,
            quantity_formula=row.get("quantity_formula") or "",
            unit_price=unit_price,
            unit_price_formula=row.get("unit_price_formula") or "",
            amount=amount,
            vendor_name=row.get("vendor_name") or "",
            vendor_contact=row.get("vendor_contact") or "",
            vendor_phone=row.get("vendor_phone") or "",
            remark=row.get("remark") or "",
            image=image,
        )

    actor_id = getattr(actor, "id", None)
    transaction.on_commit(lambda: enqueue_bom_document_generation(bom.id, actor_id))
    refreshed = (
        Bom.objects.filter(pk=bom.pk)
        .prefetch_related("items", "items__image")
        .select_related("order")
        .first()
    )
    return {"bom": refreshed, "warnings": warnings}
