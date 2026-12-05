"""Apply parsed Ordersheet import onto an existing Ordersheet and enqueue regenerate."""
from __future__ import annotations

import logging
from io import BytesIO

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction

from apps.boms.serializers import compressUploadedImage
from apps.ordersheets.import_parser import OrdersheetImportError, parseOrdersheetWorkbook
from apps.ordersheets.models import (
    Ordersheet,
    OrdersheetImage,
    OrdersheetItem,
    OrdersheetItemImage,
)
from apps.ordersheets.tasks import enqueue_ordersheet_document_generation

logger = logging.getLogger(__name__)


def _saveImage(ordersheet: Ordersheet, raw: bytes, index: int) -> OrdersheetImage | None:
    if not raw:
        return None
    uploaded = SimpleUploadedFile(
        f"import_{index}.png",
        raw,
        content_type="image/png",
    )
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
            logger.warning("ordersheet import: image compress failed", exc_info=True)
            return None
    name = f"ordersheet_{ordersheet.id}_import_{index}{ext}"
    image = OrdersheetImage(ordersheet=ordersheet, width=width or 0, height=height or 0)
    image.file.save(name, ContentFile(data), save=False)
    image.save()
    return image


def assertOrdersheetOrderNo(*, ordersheet: Ordersheet, file_order_no: str):
    expected = (ordersheet.order.order_no if ordersheet.order_id else "").strip()
    actual = (file_order_no or "").strip()
    if actual and expected and actual != expected:
        raise OrdersheetImportError(
            "ORDERSHEET_IMPORT_ORDER_MISMATCH",
            f"文件订单号 {actual} 与当前订单 {expected} 不一致",
        )


@transaction.atomic
def applyOrdersheetImport(*, ordersheet: Ordersheet, file_bytes: bytes, actor) -> dict:
    """
    Replace header + items from workbook bytes, then queue document generation.
    Returns {"ordersheet": Ordersheet, "warnings": list[str]}.
    """
    parsed = parseOrdersheetWorkbook(file_bytes)
    header = parsed["header"]
    items = parsed["items"]
    warnings = list(parsed.get("warnings") or [])
    assertOrdersheetOrderNo(
        ordersheet=ordersheet, file_order_no=parsed.get("file_order_no") or ""
    )

    ordersheet.customer_display = header.get("customer_display") or ""
    ordersheet.end_customer_display = header.get("end_customer_display") or ""
    ordersheet.order_date = header.get("order_date")
    ordersheet.export_date = header.get("export_date")
    ordersheet.export_method = header.get("export_method") or ""
    ordersheet.note = header.get("note") or ""
    ordersheet.design_issue = header.get("design_issue") or ""
    ordersheet.generation_status = Ordersheet.GenerationStatus.PENDING
    ordersheet.generation_error = ""
    ordersheet.save(
        update_fields=[
            "customer_display",
            "end_customer_display",
            "order_date",
            "export_date",
            "export_method",
            "note",
            "design_issue",
            "generation_status",
            "generation_error",
            "updated_at",
        ]
    )

    ordersheet.items.all().delete()
    ordersheet.images.all().delete()

    image_index = 0
    for idx, row in enumerate(items, start=1):
        image = None
        raw = row.get("image_bytes")
        if raw:
            image_index += 1
            image = _saveImage(ordersheet, raw, image_index)
            if image is None:
                warnings.append(f"第 {idx} 行主图保存失败")
        item = OrdersheetItem.objects.create(
            ordersheet=ordersheet,
            line_no=row.get("line_no") or idx,
            description=row.get("description") or "",
            model_no=row.get("model_no") or "",
            quantity=row.get("quantity"),
            spare_quantity=row.get("spare_quantity"),
            note_link=row.get("note_link") or "",
            hs_code=row.get("hs_code") or "",
            picture_text=row.get("picture_text") or "",
            image=image,
        )
        for extra_raw in row.get("extra_image_bytes") or []:
            image_index += 1
            extra = _saveImage(ordersheet, extra_raw, image_index)
            if extra is None:
                warnings.append(f"第 {idx} 行附图保存失败")
                continue
            OrdersheetItemImage.objects.create(
                item=item,
                image=extra,
                sort_order=item.extra_images.count() + 1,
            )

    actor_id = getattr(actor, "id", None)
    transaction.on_commit(
        lambda: enqueue_ordersheet_document_generation(ordersheet.id, actor_id)
    )

    refreshed = (
        Ordersheet.objects.filter(pk=ordersheet.pk)
        .prefetch_related("items", "items__image", "items__extra_images")
        .select_related("order")
        .first()
    )
    return {"ordersheet": refreshed, "warnings": warnings}
