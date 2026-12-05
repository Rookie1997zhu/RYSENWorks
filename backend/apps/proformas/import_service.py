"""Create a new PI draft from uploaded workbook bytes."""
from __future__ import annotations

import logging
from io import BytesIO

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.utils import timezone

from apps.boms.serializers import compressUploadedImage
from apps.proformas.import_parser import ProformaImportError, parseProformaWorkbook
from apps.proformas.models import (
    ProformaImage,
    ProformaInvoice,
    ProformaInvoiceItem,
    ProformaItemImage,
)
from apps.proformas.serializers import defaultPiNo
from apps.proformas.tasks import enqueue_proforma_document_generation

logger = logging.getLogger(__name__)


def _saveImage(proforma: ProformaInvoice, raw: bytes, index: int) -> ProformaImage | None:
    if not raw:
        return None
    uploaded = SimpleUploadedFile(f"pi_import_{index}.png", raw, content_type="image/png")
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
            logger.warning("pi import: image compress failed", exc_info=True)
            return None
    name = f"proforma_{proforma.id}_import_{index}{ext}"
    image = ProformaImage(proforma=proforma, width=width or 0, height=height or 0)
    image.file.save(name, ContentFile(data), save=False)
    image.save()
    return image


@transaction.atomic
def applyProformaImport(*, order, file_bytes: bytes, actor) -> dict:
    parsed = parseProformaWorkbook(file_bytes)
    header = parsed["header"]
    items = parsed["items"]
    warnings = list(parsed.get("warnings") or [])

    file_order_no = (parsed.get("file_order_no") or "").strip()
    expected = (order.order_no or "").strip()
    if file_order_no and expected and file_order_no != expected:
        raise ProformaImportError(
            "PI_IMPORT_ORDER_MISMATCH",
            f"文件订单号 {file_order_no} 与当前订单 {expected} 不一致",
        )

    issue_date = header.get("issue_date") or timezone.localdate()
    proforma = ProformaInvoice.objects.create(
        order=order,
        created_by=actor,
        customer=getattr(order, "customer", None),
        pi_no=header.get("pi_no") or defaultPiNo(issue_date),
        issue_date=issue_date,
        customer_name=header.get("customer_name") or "",
        customer_contact=header.get("customer_contact") or "",
        customer_phone=header.get("customer_phone") or "",
        customer_fax=header.get("customer_fax") or "",
        customer_address=header.get("customer_address") or "",
        offer_note=header.get("offer_note") or "",
        payment_terms=header.get("payment_terms") or "",
        remark=header.get("remark") or "",
        exchange_rate=header.get("exchange_rate"),
        order_amount_krw=header.get("order_amount_krw"),
        freight_note=header.get("freight_note") or "",
        freight_amount=header.get("freight_amount"),
        side_schedule_note=header.get("side_schedule_note") or "",
        side_owner_note=header.get("side_owner_note") or "",
        side_payment_note=header.get("side_payment_note") or "",
        side_shipping_note=header.get("side_shipping_note") or "",
        status=ProformaInvoice.Status.DRAFT,
        generation_status=ProformaInvoice.GenerationStatus.PENDING,
    )

    image_index = 0
    for idx, row in enumerate(items, start=1):
        image = None
        raw = row.get("image_bytes")
        if raw:
            image_index += 1
            image = _saveImage(proforma, raw, image_index)
            if image is None:
                warnings.append(f"第 {idx} 行主图保存失败")
        item = ProformaInvoiceItem.objects.create(
            proforma=proforma,
            line_no=idx,
            source_line_no=row.get("source_line_no") or str(idx),
            model_name=row.get("model_name") or "",
            quantity=row.get("quantity"),
            unit_price=row.get("unit_price"),
            real_price=row.get("real_price"),
            remark=row.get("remark") or "",
            picture_text=row.get("picture_text") or "",
            image=image,
        )
        for extra_raw in row.get("extra_image_bytes") or []:
            image_index += 1
            extra = _saveImage(proforma, extra_raw, image_index)
            if extra is None:
                warnings.append(f"第 {idx} 行附图保存失败")
                continue
            ProformaItemImage.objects.create(
                item=item,
                image=extra,
                sort_order=item.extra_images.count() + 1,
            )

    actor_id = getattr(actor, "id", None)
    transaction.on_commit(
        lambda: enqueue_proforma_document_generation(proforma.id, actor_id)
    )
    refreshed = (
        ProformaInvoice.objects.filter(pk=proforma.pk)
        .prefetch_related("items", "items__image", "items__extra_images")
        .select_related("order", "customer")
        .first()
    )
    return {"proforma": refreshed, "warnings": warnings}
