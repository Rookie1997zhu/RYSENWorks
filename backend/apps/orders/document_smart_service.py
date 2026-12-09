"""Upload, preview, and confirm Ordersheet / PI / shipment smart imports."""
from __future__ import annotations

import base64
import hashlib
import logging
import uuid
from datetime import date
from decimal import Decimal, InvalidOperation

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.utils import timezone

from apps.boms.serializers import compressUploadedImage
from apps.common.permission_registry import userHasPermission
from apps.logistics.models import Shipment, ShipmentItem, ShipmentPhoto
from apps.orders.document_smart_extract import (
    TARGET_ORDERSHEET,
    TARGET_PROFORMA,
    TARGET_SHIPMENT,
    DocumentSmartError,
    extractDocumentPreview,
)
from apps.orders.models import DocumentSmartImport, Order
from apps.ordersheets.models import Ordersheet, OrdersheetImage, OrdersheetItem, OrdersheetItemImage
from apps.ordersheets.prefill import ordersheetItemsFromProforma, proformaItemsFromOrdersheet
from apps.ordersheets.tasks import enqueue_ordersheet_document_generation
from apps.proformas.models import ProformaImage, ProformaInvoice, ProformaInvoiceItem
from apps.proformas.serializers import defaultPiNo
from apps.proformas.tasks import enqueue_proforma_document_generation

logger = logging.getLogger(__name__)

CREATE_PERMISSION = {
    TARGET_ORDERSHEET: "ordersheet.create",
    TARGET_PROFORMA: "pi.create",
    TARGET_SHIPMENT: "shipment.create",
}
COUNTERPART = {
    TARGET_ORDERSHEET: TARGET_PROFORMA,
    TARGET_PROFORMA: TARGET_ORDERSHEET,
}


def sha256Bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def permissionForTarget(kind: str) -> str:
    try:
        return CREATE_PERMISSION[kind]
    except KeyError as exc:
        raise DocumentSmartError("DOC_SMART_BAD_TARGET", "不支持的单据类型") from exc


def publicPreview(preview: dict | None) -> dict:
    data = dict(preview or {})
    data.pop("_images", None)
    items = []
    for row in data.get("items") or []:
        if not isinstance(row, dict):
            continue
        clean = dict(row)
        clean.pop("image_bytes", None)
        clean.pop("extra_image_bytes", None)
        extras = clean.get("extra_image_tokens") or []
        clean["has_image"] = bool(
            clean.get("has_image") or clean.get("image_token") or extras
        )
        clean["has_extra_images"] = bool(extras)
        items.append(clean)
    data["items"] = items
    return data


def enqueue_document_smart_import(import_id: int) -> None:
    import django_rq
    from rq import Retry

    queue = django_rq.get_queue("archive")
    queue.enqueue(
        run_document_smart_import,
        import_id,
        job_timeout=600,
        result_ttl=3600,
        failure_ttl=86400,
        retry=Retry(max=2, interval=[20, 60]),
    )


def createDocumentSmartImport(*, order, uploaded, actor, target_kind: str) -> DocumentSmartImport:
    permissionForTarget(target_kind)
    name = (getattr(uploaded, "name", "") or "").strip()
    lower = name.lower()
    if not (lower.endswith(".xlsx") or lower.endswith(".pdf")):
        raise DocumentSmartError("DOC_SMART_UNSUPPORTED", "仅支持 .xlsx 或 .pdf 文件")
    data = uploaded.read()
    if not data:
        raise DocumentSmartError("DOC_SMART_EMPTY_FILE", "文件为空")
    job = DocumentSmartImport(
        order=order,
        created_by=actor,
        target_kind=target_kind,
        original_name=name[:255],
        file_sha256=sha256Bytes(data),
        status=DocumentSmartImport.Status.PENDING,
    )
    job.source_file.save(f"smart_{job.file_sha256[:12]}_{name[-80:]}", ContentFile(data), save=False)
    job.save()
    enqueue_document_smart_import(job.id)
    return job


def _attachImageTokens(preview: dict) -> dict:
    images = {}
    items = []
    for row in preview.get("items") or []:
        item = dict(row)
        blob = item.pop("image_bytes", None)
        extras = item.pop("extra_image_bytes", None) or []
        if blob:
            token = uuid.uuid4().hex
            images[token] = base64.b64encode(blob).decode("ascii")
            item["image_token"] = token
        else:
            item["image_token"] = ""
        extra_tokens = []
        for extra_blob in extras:
            if not extra_blob:
                continue
            token = uuid.uuid4().hex
            images[token] = base64.b64encode(extra_blob).decode("ascii")
            extra_tokens.append(token)
        item["extra_image_tokens"] = extra_tokens
        item["has_image"] = bool(item["image_token"] or extra_tokens)
        items.append(item)
    preview = dict(preview)
    preview["items"] = items
    preview["_images"] = images
    return preview


def run_document_smart_import(import_id: int) -> dict:
    job = DocumentSmartImport.objects.select_related("order", "created_by").filter(pk=import_id).first()
    if job is None:
        return {"ok": False, "code": "NOT_FOUND"}
    if job.status in (
        DocumentSmartImport.Status.READY,
        DocumentSmartImport.Status.CONFIRMED,
        DocumentSmartImport.Status.CANCELLED,
    ):
        return {"ok": True, "status": job.status}
    job.status = DocumentSmartImport.Status.PROCESSING
    job.error = ""
    job.save(update_fields=["status", "error", "updated_at"])
    try:
        job.source_file.open("rb")
        try:
            file_bytes = job.source_file.read()
        finally:
            job.source_file.close()
        preview, calls, source_kind = extractDocumentPreview(
            file_bytes=file_bytes,
            filename=job.original_name,
            target_kind=job.target_kind,
            user_id=getattr(job.created_by, "id", None),
            expected_order_no=job.order.order_no,
        )
        preview = _attachImageTokens(preview)
        job.preview = preview
        job.warnings = list(preview.get("issues") or [])
        job.source_kind = source_kind
        job.ai_calls = calls
        job.status = DocumentSmartImport.Status.READY
        job.extracted_at = timezone.now()
        job.error = ""
        job.save(
            update_fields=[
                "preview",
                "warnings",
                "source_kind",
                "ai_calls",
                "status",
                "extracted_at",
                "error",
                "updated_at",
            ]
        )
        return {"ok": True, "items": len(preview.get("items") or [])}
    except DocumentSmartError as exc:
        logger.warning("document smart import failed id=%s code=%s", import_id, exc.code)
        DocumentSmartImport.objects.filter(pk=import_id).update(
            status=DocumentSmartImport.Status.FAILED,
            error=f"{exc.code}: {exc.message}"[:480],
            updated_at=timezone.now(),
        )
        return {"ok": False, "code": exc.code}
    except Exception as exc:
        logger.exception("document smart import unexpected id=%s", import_id)
        DocumentSmartImport.objects.filter(pk=import_id).update(
            status=DocumentSmartImport.Status.FAILED,
            error=str(exc)[:480],
            updated_at=timezone.now(),
        )
        return {"ok": False, "code": "UNEXPECTED"}


def _decimal(value, default=None):
    if value in (None, ""):
        return default
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return default


def _isoDate(value):
    text = str(value or "")[:10]
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def updateDocumentSmartImportPreview(*, job: DocumentSmartImport, preview: dict) -> DocumentSmartImport:
    if job.status not in (DocumentSmartImport.Status.READY, DocumentSmartImport.Status.FAILED):
        raise DocumentSmartError("DOC_SMART_BAD_STATE", "仅待核对或失败任务可修改预览")
    incoming = preview.get("items")
    if not isinstance(incoming, list):
        raise DocumentSmartError("VALIDATION_ERROR", "items 必须为列表")
    old = job.preview or {}
    old_items = [row for row in (old.get("items") or []) if isinstance(row, dict)]
    images = dict(old.get("_images") or {})
    cleaned = []
    for idx, row in enumerate(incoming):
        if not isinstance(row, dict):
            continue
        previous = old_items[idx] if idx < len(old_items) else {}
        item = dict(row)
        item.pop("image_bytes", None)
        item.pop("extra_image_bytes", None)
        token = str(item.get("image_token") or "")
        if token not in images:
            token = str(previous.get("image_token") or "")
            item["image_token"] = token
        extra_tokens = []
        for raw_token in item.get("extra_image_tokens") or previous.get("extra_image_tokens") or []:
            extra = str(raw_token or "")
            if extra and extra in images:
                extra_tokens.append(extra)
        item["extra_image_tokens"] = extra_tokens
        item["has_image"] = bool((token and token in images) or extra_tokens)
        item["line_no"] = idx + 1
        cleaned.append(item)
    header = preview.get("header") if isinstance(preview.get("header"), dict) else dict(old.get("header") or {})
    stored = dict(old)
    stored["header"] = header
    stored["items"] = cleaned
    stored["_images"] = images
    file_no = str((old.get("header") or {}).get("file_order_no") or "")
    expected = job.order.order_no or ""
    stored["order_mismatch"] = bool(file_no and expected and file_no != expected)
    issues = [str(x) for x in (preview.get("issues") or old.get("issues") or []) if "订单号" not in str(x)]
    if stored["order_mismatch"]:
        issues.append(f"文件订单号 {file_no} 与当前订单 {expected} 不一致")
    stored["issues"] = issues
    job.preview = stored
    job.warnings = issues
    if job.status == DocumentSmartImport.Status.FAILED and cleaned:
        job.status = DocumentSmartImport.Status.READY
        job.error = ""
    job.save(update_fields=["preview", "warnings", "status", "error", "updated_at"])
    return job


def _tokenBytes(preview: dict, token: str) -> bytes:
    raw = (preview.get("_images") or {}).get(str(token or "")) or ""
    if not raw:
        return b""
    try:
        return base64.b64decode(raw)
    except Exception:
        return b""


def _imageBytes(preview: dict, row: dict) -> bytes:
    return _tokenBytes(preview, str(row.get("image_token") or ""))


def _saveImage(model, owner_field: str, owner, raw: bytes, index: int):
    if not raw:
        return None
    uploaded = SimpleUploadedFile(f"smart_{index}.png", raw, content_type="image/png")
    try:
        data, _ctype, width, height, ext = compressUploadedImage(uploaded)
    except Exception:
        logger.warning("document smart image compress failed", exc_info=True)
        return None
    image = model(width=width, height=height, **{owner_field: owner})
    image.file.save(f"smart_{index}{ext}", ContentFile(data), save=True)
    return image


def _blocking(preview: dict, kind: str) -> list[str]:
    messages = []
    if preview.get("order_mismatch"):
        messages.append("订单号不一致，不能确认")
    header = preview.get("header") or {}
    if kind == TARGET_SHIPMENT and header.get("transport_mode") not in ("air", "sea"):
        messages.append("请先选择空运或海运")
    for row in preview.get("items") or []:
        if row.get("excluded"):
            continue
        issues = row.get("issues") or []
        if "uncertain_ocr" in issues:
            messages.append(f"第{row.get('line_no')}行识别不确定，请修正或排除")
        if "quantity_missing" in issues:
            messages.append(f"第{row.get('line_no')}行缺少数量")
        if "name_missing" in issues:
            messages.append(f"第{row.get('line_no')}行缺少品名")
    return messages


def _latestDraftOrdersheet(order) -> Ordersheet | None:
    return (
        Ordersheet.objects.filter(order=order, status=Ordersheet.Status.DRAFT)
        .order_by("-id")
        .first()
    )


def _latestDraftProforma(order) -> ProformaInvoice | None:
    return (
        ProformaInvoice.objects.filter(order=order, status=ProformaInvoice.Status.DRAFT)
        .order_by("-id")
        .first()
    )


def _draftTarget(kind: str, obj) -> dict:
    return {"kind": kind, "id": obj.id, "status": obj.status}


def _collectOverwriteTargets(order, kind: str) -> dict:
    targets: dict = {}
    if kind == TARGET_ORDERSHEET:
        sheet = _latestDraftOrdersheet(order)
        if sheet:
            targets["primary"] = _draftTarget(TARGET_ORDERSHEET, sheet)
        pi = _latestDraftProforma(order)
        if pi:
            targets["pair"] = _draftTarget(TARGET_PROFORMA, pi)
    elif kind == TARGET_PROFORMA:
        pi = _latestDraftProforma(order)
        if pi:
            targets["primary"] = _draftTarget(TARGET_PROFORMA, pi)
        sheet = _latestDraftOrdersheet(order)
        if sheet:
            targets["pair"] = _draftTarget(TARGET_ORDERSHEET, sheet)
    return targets


def _clearOrdersheetContent(sheet: Ordersheet) -> None:
    OrdersheetItem.objects.filter(ordersheet=sheet).delete()
    OrdersheetImage.objects.filter(ordersheet=sheet).delete()


def _clearProformaContent(proforma: ProformaInvoice) -> None:
    ProformaInvoiceItem.objects.filter(proforma=proforma).delete()
    ProformaImage.objects.filter(proforma=proforma).delete()


def _applyOrdersheetHeader(sheet: Ordersheet, order, preview: dict) -> None:
    header = preview.get("header") or {}
    sheet.customer_display = str(header.get("customer_display") or "")[:300]
    sheet.end_customer_display = str(header.get("end_customer_display") or "")[:300]
    sheet.order_date = _isoDate(header.get("order_date")) or timezone.localdate()
    sheet.export_date = _isoDate(header.get("export_date")) or order.delivery_date
    sheet.export_method = str(header.get("export_method") or "")[:200]
    sheet.note = str(header.get("note") or "")[:500]
    sheet.design_issue = str(header.get("design_issue") or "")
    sheet.status = Ordersheet.Status.DRAFT
    sheet.generation_status = Ordersheet.GenerationStatus.PENDING


def _fillOrdersheetItems(sheet: Ordersheet, preview: dict) -> None:
    image_index = 0
    line_no = 0
    for row in preview.get("items") or []:
        if row.get("excluded"):
            continue
        line_no += 1
        image_index += 1
        image = _saveImage(
            OrdersheetImage, "ordersheet", sheet, _imageBytes(preview, row), image_index
        )
        item = OrdersheetItem.objects.create(
            ordersheet=sheet,
            line_no=line_no,
            description=str(row.get("description") or "")[:300],
            model_no=str(row.get("model_no") or "")[:200],
            quantity=_decimal(row.get("quantity"), Decimal("0")),
            spare_quantity=_decimal(row.get("spare_quantity"), Decimal("0")),
            note_link=str(row.get("note_link") or "")[:500],
            hs_code=str(row.get("hs_code") or "")[:50],
            image=image,
        )
        for extra_token in row.get("extra_image_tokens") or []:
            raw = _tokenBytes(preview, extra_token)
            if not raw:
                continue
            image_index += 1
            extra = _saveImage(OrdersheetImage, "ordersheet", sheet, raw, image_index)
            if extra is None:
                continue
            OrdersheetItemImage.objects.create(
                item=item,
                image=extra,
                sort_order=item.extra_images.count() + 1,
            )


def _createOrdersheet(order, actor, preview) -> Ordersheet:
    sheet = Ordersheet.objects.create(
        order=order,
        created_by=actor,
        status=Ordersheet.Status.DRAFT,
        generation_status=Ordersheet.GenerationStatus.PENDING,
    )
    _applyOrdersheetHeader(sheet, order, preview)
    sheet.save()
    _fillOrdersheetItems(sheet, preview)
    return sheet


def _overwriteOrdersheet(sheet: Ordersheet, order, preview: dict) -> Ordersheet:
    _clearOrdersheetContent(sheet)
    _applyOrdersheetHeader(sheet, order, preview)
    sheet.save()
    _fillOrdersheetItems(sheet, preview)
    return sheet


def _applyProformaHeader(proforma: ProformaInvoice, order, preview: dict) -> None:
    header = preview.get("header") or {}
    issue_date = _isoDate(header.get("issue_date")) or timezone.localdate()
    proforma.customer = order.customer
    proforma.pi_no = str(header.get("pi_no") or "")[:64] or defaultPiNo(issue_date)
    proforma.issue_date = issue_date
    proforma.customer_name = str(header.get("customer_name") or "")[:200]
    proforma.customer_contact = str(header.get("customer_contact") or "")[:100]
    proforma.customer_phone = str(header.get("customer_phone") or "")[:50]
    proforma.customer_fax = str(header.get("customer_fax") or "")[:50]
    proforma.customer_address = str(header.get("customer_address") or "")
    proforma.payment_terms = str(header.get("payment_terms") or "")
    proforma.remark = str(header.get("remark") or "")
    proforma.exchange_rate = _decimal(header.get("exchange_rate"))
    proforma.order_amount_krw = _decimal(header.get("order_amount_krw"))
    proforma.freight_note = str(header.get("freight_note") or "")[:200]
    proforma.freight_amount = _decimal(header.get("freight_amount"))
    proforma.status = ProformaInvoice.Status.DRAFT
    proforma.generation_status = ProformaInvoice.GenerationStatus.PENDING


def _fillProformaItems(proforma: ProformaInvoice, preview: dict) -> None:
    line_no = 0
    for row in preview.get("items") or []:
        if row.get("excluded"):
            continue
        line_no += 1
        image = _saveImage(
            ProformaImage, "proforma", proforma, _imageBytes(preview, row), line_no
        )
        ProformaInvoiceItem.objects.create(
            proforma=proforma,
            line_no=line_no,
            source_line_no=str(line_no),
            model_name=str(row.get("model_name") or row.get("description") or "")[:200],
            quantity=_decimal(row.get("quantity"), Decimal("0")),
            unit_price=_decimal(row.get("unit_price"), Decimal("0")),
            real_price=_decimal(row.get("real_price"), Decimal("0")),
            remark=str(row.get("remark") or ""),
            image=image,
        )


def _createProforma(order, actor, preview) -> ProformaInvoice:
    proforma = ProformaInvoice.objects.create(
        order=order,
        created_by=actor,
        customer=order.customer,
        status=ProformaInvoice.Status.DRAFT,
        generation_status=ProformaInvoice.GenerationStatus.PENDING,
    )
    _applyProformaHeader(proforma, order, preview)
    proforma.save()
    _fillProformaItems(proforma, preview)
    return proforma


def _overwriteProforma(proforma: ProformaInvoice, order, preview: dict) -> ProformaInvoice:
    _clearProformaContent(proforma)
    _applyProformaHeader(proforma, order, preview)
    proforma.save()
    _fillProformaItems(proforma, preview)
    return proforma


def _overwriteProformaFromOrdersheet(proforma: ProformaInvoice, primary: Ordersheet) -> ProformaInvoice:
    _clearProformaContent(proforma)
    proforma.status = ProformaInvoice.Status.DRAFT
    proforma.generation_status = ProformaInvoice.GenerationStatus.PENDING
    proforma.save(update_fields=["status", "generation_status", "updated_at"])
    for payload in proformaItemsFromOrdersheet(primary, proforma):
        ProformaInvoiceItem.objects.create(proforma=proforma, **payload)
    return proforma


def _overwriteOrdersheetFromProforma(sheet: Ordersheet, primary: ProformaInvoice) -> Ordersheet:
    _clearOrdersheetContent(sheet)
    sheet.status = Ordersheet.Status.DRAFT
    sheet.generation_status = Ordersheet.GenerationStatus.PENDING
    sheet.save(update_fields=["status", "generation_status", "updated_at"])
    for payload in ordersheetItemsFromProforma(primary, sheet):
        OrdersheetItem.objects.create(ordersheet=sheet, **payload)
    return sheet


def _createShipment(order, actor, preview) -> Shipment:
    header = preview.get("header") or {}
    mode = header.get("transport_mode")
    shipment = Shipment(
        order=order,
        created_by=actor,
        transport_mode=mode,
        invoice_no=str(header.get("invoice_no") or "")[:100],
        invoice_date=_isoDate(header.get("invoice_date")),
        payment_terms=str(header.get("payment_terms") or "T/T")[:50],
        consignee_name=str(header.get("consignee_name") or "")[:200],
        consignee_address=str(header.get("consignee_address") or "")[:500],
        port_of_loading=str(header.get("port_of_loading") or "")[:100],
        final_destination=str(header.get("final_destination") or "")[:100],
        bl_no=str(header.get("bl_no") or "")[:100],
        payment_type=header.get("payment_type") if header.get("payment_type") in ("collect", "prepaid") else Shipment.PaymentType.COLLECT,
        customer=order.customer,
        end_customer=order.end_customer,
        generation_status=Shipment.GenerationStatus.IDLE,
    )
    shipment.save()
    line = 0
    for row in preview.get("items") or []:
        if row.get("excluded"):
            continue
        line += 1
        photo = _saveImage(ShipmentPhoto, "shipment", shipment, _imageBytes(preview, row), line)
        qty = _decimal(row.get("quantity"), Decimal("0")).quantize(Decimal("0.01"))
        ShipmentItem.objects.create(
            shipment=shipment,
            line_no=line,
            description=str(row.get("description") or "")[:300],
            name_cn=str(row.get("name_cn") or "")[:200],
            quantity=qty,
            qty_per_carton=_decimal(row.get("qty_per_carton")),
            cartons=_decimal(row.get("cartons")),
            gross_per_carton=_decimal(row.get("gross_per_carton")),
            net_per_carton=_decimal(row.get("net_per_carton")),
            length_cm=_decimal(row.get("length_cm")),
            width_cm=_decimal(row.get("width_cm")),
            height_cm=_decimal(row.get("height_cm")),
            hs_code=str(row.get("hs_code") or "")[:50],
            shipping_mark=str(row.get("shipping_mark") or "")[:200],
            material=str(row.get("material") or "")[:100],
            brand=str(row.get("brand") or "")[:100],
            art_no=str(row.get("art_no") or "")[:100],
            unit_price=_decimal(row.get("unit_price")),
            product_photo=photo,
        )
    return shipment


def _pair(order, actor, primary, kind: str, *, overwrite: bool = False):
    if kind == TARGET_SHIPMENT:
        return DocumentSmartImport.PairStatus.NOT_APPLICABLE, None, None
    if kind == TARGET_ORDERSHEET:
        if not userHasPermission(actor, "pi.create"):
            return DocumentSmartImport.PairStatus.SKIPPED_PERMISSION, None, None
        draft = _latestDraftProforma(order)
        if draft is not None:
            if not overwrite:
                raise DocumentSmartError(
                    "DOC_SMART_OVERWRITE_REQUIRED",
                    "本订单已有草稿，确认后将覆盖",
                    errors={"pair": _draftTarget(TARGET_PROFORMA, draft)},
                )
            proforma = _overwriteProformaFromOrdersheet(draft, primary)
            return DocumentSmartImport.PairStatus.OVERWRITTEN, None, proforma
        if ProformaInvoice.objects.filter(order=order).exists():
            return DocumentSmartImport.PairStatus.SKIPPED_EXISTS, None, None
        issue_date = timezone.localdate()
        proforma = ProformaInvoice.objects.create(
            order=order,
            created_by=actor,
            customer=order.customer,
            pi_no=defaultPiNo(issue_date),
            issue_date=issue_date,
            status=ProformaInvoice.Status.DRAFT,
            generation_status=ProformaInvoice.GenerationStatus.PENDING,
        )
        for payload in proformaItemsFromOrdersheet(primary, proforma):
            ProformaInvoiceItem.objects.create(proforma=proforma, **payload)
        return DocumentSmartImport.PairStatus.CREATED, None, proforma
    if not userHasPermission(actor, "ordersheet.create"):
        return DocumentSmartImport.PairStatus.SKIPPED_PERMISSION, None, None
    draft = _latestDraftOrdersheet(order)
    if draft is not None:
        if not overwrite:
            raise DocumentSmartError(
                "DOC_SMART_OVERWRITE_REQUIRED",
                "本订单已有草稿，确认后将覆盖",
                errors={"pair": _draftTarget(TARGET_ORDERSHEET, draft)},
            )
        sheet = _overwriteOrdersheetFromProforma(draft, primary)
        return DocumentSmartImport.PairStatus.OVERWRITTEN, sheet, None
    if Ordersheet.objects.filter(order=order).exists():
        return DocumentSmartImport.PairStatus.SKIPPED_EXISTS, None, None
    sheet = Ordersheet.objects.create(
        order=order,
        created_by=actor,
        order_date=timezone.localdate(),
        export_date=order.delivery_date,
        status=Ordersheet.Status.DRAFT,
        generation_status=Ordersheet.GenerationStatus.PENDING,
    )
    for payload in ordersheetItemsFromProforma(primary, sheet):
        OrdersheetItem.objects.create(ordersheet=sheet, **payload)
    return DocumentSmartImport.PairStatus.CREATED, sheet, None


@transaction.atomic
def confirmDocumentSmartImport(
    *, job: DocumentSmartImport, actor, overwrite: bool = False
) -> DocumentSmartImport:
    locked = DocumentSmartImport.objects.select_for_update().get(pk=job.pk)
    if locked.status == DocumentSmartImport.Status.CONFIRMED:
        return locked
    if locked.status != DocumentSmartImport.Status.READY:
        raise DocumentSmartError("DOC_SMART_BAD_STATE", "仅待核对任务可确认")
    Order.objects.select_for_update().get(pk=locked.order_id)
    preview = locked.preview or {}
    active = [row for row in (preview.get("items") or []) if not row.get("excluded")]
    if not active:
        raise DocumentSmartError("DOC_SMART_EMPTY", "没有可导入的明细行")
    blocking = _blocking({**preview, "items": active}, locked.target_kind)
    if blocking:
        raise DocumentSmartError("DOC_SMART_NEEDS_REVIEW", "；".join(blocking[:5]))
    order = locked.order
    targets = _collectOverwriteTargets(order, locked.target_kind)
    if targets and not overwrite:
        raise DocumentSmartError(
            "DOC_SMART_OVERWRITE_REQUIRED",
            "本订单已有草稿，确认后将覆盖",
            errors=targets,
        )
    if locked.target_kind == TARGET_ORDERSHEET:
        draft = _latestDraftOrdersheet(order)
        if draft is not None and overwrite:
            primary = _overwriteOrdersheet(draft, order, preview)
        else:
            primary = _createOrdersheet(order, actor, preview)
        locked.result_ordersheet = primary
    elif locked.target_kind == TARGET_PROFORMA:
        draft = _latestDraftProforma(order)
        if draft is not None and overwrite:
            primary = _overwriteProforma(draft, order, preview)
        else:
            primary = _createProforma(order, actor, preview)
        locked.result_proforma = primary
    else:
        primary = _createShipment(order, actor, preview)
        locked.result_shipment = primary
    pair_status, pair_sheet, pair_pi = _pair(
        order, actor, primary, locked.target_kind, overwrite=overwrite
    )
    locked.pair_status = pair_status
    locked.pair_ordersheet = pair_sheet
    locked.pair_proforma = pair_pi
    locked.status = DocumentSmartImport.Status.CONFIRMED
    locked.confirmed_at = timezone.now()
    locked.save()
    actor_id = getattr(actor, "id", None)
    if locked.result_ordersheet_id:
        transaction.on_commit(lambda: enqueue_ordersheet_document_generation(locked.result_ordersheet_id, actor_id))
    if locked.result_proforma_id:
        transaction.on_commit(lambda: enqueue_proforma_document_generation(locked.result_proforma_id, actor_id))
    if locked.pair_ordersheet_id:
        transaction.on_commit(lambda: enqueue_ordersheet_document_generation(locked.pair_ordersheet_id, actor_id))
    if locked.pair_proforma_id:
        transaction.on_commit(lambda: enqueue_proforma_document_generation(locked.pair_proforma_id, actor_id))
    return locked


def cancelDocumentSmartImport(*, job: DocumentSmartImport) -> DocumentSmartImport:
    if job.status == DocumentSmartImport.Status.CONFIRMED:
        raise DocumentSmartError("DOC_SMART_BAD_STATE", "已确认任务不能取消")
    job.status = DocumentSmartImport.Status.CANCELLED
    job.save(update_fields=["status", "updated_at"])
    return job


def retryDocumentSmartImport(*, job: DocumentSmartImport) -> DocumentSmartImport:
    if job.status not in (DocumentSmartImport.Status.FAILED, DocumentSmartImport.Status.CANCELLED):
        raise DocumentSmartError("DOC_SMART_BAD_STATE", "仅失败或已取消任务可重试")
    job.status = DocumentSmartImport.Status.PENDING
    job.error = ""
    job.save(update_fields=["status", "error", "updated_at"])
    enqueue_document_smart_import(job.id)
    return job
