"""Lifecycle for BomSmartImport: upload -> extract -> preview edit -> confirm."""
from __future__ import annotations

import base64
import hashlib
import logging
import uuid
from decimal import Decimal, InvalidOperation

from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone

from apps.boms.import_service import _saveImage
from apps.boms.models import Bom, BomItem, BomSmartImport
from apps.boms.serializers import deriveAmount
from apps.boms.smart_extract import BomSmartExtractError, extractBomSmartPreview
from apps.boms.tasks import enqueue_bom_document_generation

logger = logging.getLogger(__name__)


def sha256Bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def publicPreview(preview: dict | None) -> dict:
    """Strip private image blobs before returning to clients."""
    data = dict(preview or {})
    data.pop("_images", None)
    data.pop("_image_b64", None)
    items = []
    for row in data.get("items") or []:
        if not isinstance(row, dict):
            continue
        clean = dict(row)
        clean.pop("image_bytes", None)
        clean["has_image"] = bool(clean.get("has_image") or clean.get("image_token"))
        items.append(clean)
    data["items"] = items
    return data


def enqueue_bom_smart_import(import_id: int) -> None:
    import django_rq
    from rq import Retry

    queue = django_rq.get_queue("archive")
    queue.enqueue(
        run_bom_smart_import,
        import_id,
        job_timeout=600,
        result_ttl=3600,
        failure_ttl=86400,
        retry=Retry(max=2, interval=[20, 60]),
    )


def createBomSmartImport(*, order, uploaded, actor) -> BomSmartImport:
    name = (getattr(uploaded, "name", "") or "").strip()
    lower = name.lower()
    if not (lower.endswith(".xlsx") or lower.endswith(".pdf")):
        raise BomSmartExtractError("BOM_SMART_UNSUPPORTED", "仅支持 .xlsx 或 .pdf 文件")
    data = uploaded.read()
    if not data:
        raise BomSmartExtractError("BOM_IMPORT_INVALID_TEMPLATE", "文件为空")
    digest = sha256Bytes(data)
    job = BomSmartImport(
        order=order,
        created_by=actor,
        original_name=name[:255],
        file_sha256=digest,
        status=BomSmartImport.Status.PENDING,
    )
    job.source_file.save(
        f"smart_{digest[:12]}_{name[-80:]}",
        ContentFile(data),
        save=False,
    )
    job.save()
    enqueue_bom_smart_import(job.id)
    return job


def _attachImageTokens(preview: dict) -> dict:
    images: dict[str, str] = {}
    items = []
    for row in preview.get("items") or []:
        item = dict(row)
        blob = item.pop("image_bytes", None)
        token = ""
        if blob:
            token = uuid.uuid4().hex
            images[token] = base64.b64encode(blob).decode("ascii")
            item["image_token"] = token
            item["has_image"] = True
        else:
            item["image_token"] = item.get("image_token") or ""
            item["has_image"] = bool(item.get("has_image") or item["image_token"])
        items.append(item)
    preview = dict(preview)
    preview["items"] = items
    preview["_images"] = images
    return preview


def run_bom_smart_import(import_id: int) -> dict:
    job = BomSmartImport.objects.select_related("order", "created_by").filter(pk=import_id).first()
    if job is None:
        return {"ok": False, "code": "NOT_FOUND"}
    if job.status in (
        BomSmartImport.Status.READY,
        BomSmartImport.Status.CONFIRMED,
        BomSmartImport.Status.CANCELLED,
    ):
        return {"ok": True, "status": job.status}

    job.status = BomSmartImport.Status.PROCESSING
    job.error = ""
    job.save(update_fields=["status", "error", "updated_at"])

    try:
        job.source_file.open("rb")
        try:
            file_bytes = job.source_file.read()
        finally:
            try:
                job.source_file.close()
            except Exception:
                pass
        user_id = getattr(job.created_by, "id", None)
        preview, gemini_calls, source_kind = extractBomSmartPreview(
            file_bytes=file_bytes,
            filename=job.original_name,
            user_id=user_id,
        )
        preview = _attachImageTokens(preview)
        job.preview = preview
        job.warnings = list(preview.get("issues") or []) + list(preview.get("warnings") or [])
        job.source_kind = source_kind
        job.gemini_calls = gemini_calls
        job.status = BomSmartImport.Status.READY
        job.extracted_at = timezone.now()
        job.error = ""
        job.save(
            update_fields=[
                "preview",
                "warnings",
                "source_kind",
                "gemini_calls",
                "status",
                "extracted_at",
                "error",
                "updated_at",
            ]
        )
        return {"ok": True, "items": len(preview.get("items") or [])}
    except BomSmartExtractError as exc:
        logger.warning(
            "bom smart import failed id=%s code=%s msg=%s",
            import_id,
            exc.code,
            exc.message,
        )
        BomSmartImport.objects.filter(pk=import_id).update(
            status=BomSmartImport.Status.FAILED,
            error=f"{exc.code}: {exc.message}"[:480],
            updated_at=timezone.now(),
        )
        return {"ok": False, "code": exc.code, "message": exc.message}
    except Exception as exc:
        logger.exception("bom smart import unexpected id=%s", import_id)
        BomSmartImport.objects.filter(pk=import_id).update(
            status=BomSmartImport.Status.FAILED,
            error=str(exc)[:480],
            updated_at=timezone.now(),
        )
        return {"ok": False, "code": "UNEXPECTED", "message": str(exc)}


def _parseDecimal(value) -> Decimal:
    try:
        return Decimal(str(value if value not in (None, "") else "0"))
    except (InvalidOperation, TypeError, ValueError):
        return Decimal("0")


def updateBomSmartImportPreview(*, job: BomSmartImport, preview: dict) -> BomSmartImport:
    if job.status not in (
        BomSmartImport.Status.READY,
        BomSmartImport.Status.FAILED,
    ):
        raise BomSmartExtractError(
            "BOM_SMART_BAD_STATE", "仅待核对或失败任务可修改预览"
        )
    incoming_items = preview.get("items")
    if not isinstance(incoming_items, list):
        raise BomSmartExtractError("VALIDATION_ERROR", "items 必须为列表")

    old = job.preview or {}
    old_images = dict(old.get("_images") or {})
    # Legacy support for list-based blobs
    legacy = list(old.get("_image_b64") or [])
    cleaned = []
    kept_images: dict[str, str] = {}
    for idx, row in enumerate(incoming_items):
        if not isinstance(row, dict):
            continue
        token = (row.get("image_token") or "").strip()
        if not token and idx < len(legacy) and legacy[idx]:
            token = uuid.uuid4().hex
            old_images[token] = legacy[idx]
        if token and token in old_images:
            kept_images[token] = old_images[token]
        elif token and token not in old_images:
            token = ""
        item = {
            "line_no": idx + 1,
            "row_type": row.get("row_type") or "item",
            "seq_no": (row.get("seq_no") or "")[:16],
            "group_label": (row.get("group_label") or "")[:64],
            "level": int(row.get("level") or 0),
            "part_name": (row.get("part_name") or "")[:200],
            "description": row.get("description") or "",
            "ref_no": (row.get("ref_no") or "")[:100],
            "type1": (row.get("type1") or "")[:100],
            "type_note": (row.get("type_note") or "")[:100],
            "official_vendor": (row.get("official_vendor") or "")[:200],
            "quantity": str(row.get("quantity") or "0"),
            "unit_price": str(row.get("unit_price") or "0"),
            "price_missing": bool(row.get("price_missing")),
            "vendor_name": (row.get("vendor_name") or "")[:200],
            "vendor_contact": (row.get("vendor_contact") or "")[:100],
            "vendor_phone": (row.get("vendor_phone") or "")[:50],
            "remark": row.get("remark") or "",
            "source": row.get("source") or {},
            "image_token": token,
            "has_image": bool(token),
            "issues": list(row.get("issues") or []),
            "excluded": bool(row.get("excluded")),
        }
        cleaned.append(item)

    header = preview.get("header") if isinstance(preview.get("header"), dict) else {}
    source_meta = preview.get("source_meta")
    if not isinstance(source_meta, dict):
        source_meta = old.get("source_meta") or {}
    doc_date = header.get("doc_date")
    if hasattr(doc_date, "isoformat"):
        doc_date = doc_date.isoformat()
    stored = {
        "header": {
            "title": (header.get("title") or "")[:200],
            "version": (header.get("version") or "V 1.0P")[:32],
            "doc_date": doc_date,
            "author": (header.get("author") or "")[:64],
        },
        "items": cleaned,
        "issues": list(preview.get("issues") or job.warnings or []),
        "column_map": preview.get("column_map") or old.get("column_map") or {},
        "source_meta": source_meta,
        "_images": kept_images,
    }
    job.preview = stored
    job.warnings = list(stored.get("issues") or [])
    if job.status == BomSmartImport.Status.FAILED and cleaned:
        job.status = BomSmartImport.Status.READY
        job.error = ""
    job.save(update_fields=["preview", "warnings", "status", "error", "updated_at"])
    return job


@transaction.atomic
def confirmBomSmartImport(*, job: BomSmartImport, actor) -> Bom:
    locked = BomSmartImport.objects.select_for_update().get(pk=job.pk)
    if locked.result_bom_id and locked.status == BomSmartImport.Status.CONFIRMED:
        return locked.result_bom
    if locked.status != BomSmartImport.Status.READY:
        raise BomSmartExtractError(
            "BOM_SMART_BAD_STATE", "仅待核对任务可确认生成 BOM"
        )

    preview = locked.preview or {}
    items = [r for r in (preview.get("items") or []) if not r.get("excluded")]
    if not items:
        raise BomSmartExtractError("BOM_IMPORT_EMPTY", "没有可导入的明细行")

    blocking = []
    for row in items:
        issues = row.get("issues") or []
        if row.get("row_type") == "item" and "uncertain_ocr" in issues:
            blocking.append(f"第{row.get('line_no')}行识别不确定，请修正或排除")
    meta = preview.get("source_meta") or {}
    if meta.get("quantity_kind") == "unknown" and any(
        "数量口径" in str(x) for x in (preview.get("issues") or [])
    ):
        blocking.append("请先确认数量口径（单件用量或采购总数）")
    if blocking:
        raise BomSmartExtractError(
            "BOM_SMART_NEEDS_REVIEW",
            "；".join(blocking[:5]),
        )

    header = preview.get("header") or {}
    doc_date = header.get("doc_date") or None
    if isinstance(doc_date, str) and doc_date:
        from datetime import date as date_cls

        try:
            doc_date = date_cls.fromisoformat(doc_date[:10])
        except ValueError:
            doc_date = None
    bom = Bom.objects.create(
        order=locked.order,
        created_by=actor,
        title=header.get("title") or f"{locked.order.order_no} Part List",
        version=header.get("version") or "V 1.0P",
        doc_date=doc_date,
        author=header.get("author") or "",
        status=Bom.Status.DRAFT,
        generation_status=Bom.GenerationStatus.PENDING,
    )

    images = dict(preview.get("_images") or {})
    image_index = 0
    for idx, row in enumerate(items, start=1):
        image = None
        token = (row.get("image_token") or "").strip()
        raw_b64 = images.get(token) or ""
        if raw_b64:
            try:
                raw = base64.b64decode(raw_b64)
            except Exception:
                raw = b""
            if raw:
                image_index += 1
                image = _saveImage(bom, raw, image_index)

        row_type = row.get("row_type") or BomItem.RowType.ITEM
        quantity = _parseDecimal(row.get("quantity"))
        unit_price = _parseDecimal(row.get("unit_price"))
        price_missing = bool(row.get("price_missing"))
        if row_type in (BomItem.RowType.GROUP, BomItem.RowType.PRODUCT, "group", "product"):
            amount = Decimal("0")
            if row_type in (BomItem.RowType.GROUP, "group"):
                quantity = Decimal("0")
                unit_price = Decimal("0")
            price_missing = False
        elif price_missing:
            unit_price = Decimal("0")
            amount = Decimal("0")
        else:
            amount = deriveAmount(quantity, unit_price)

        BomItem.objects.create(
            bom=bom,
            line_no=idx,
            row_type=row_type,
            seq_no=row.get("seq_no") or "",
            group_label=row.get("group_label") or "",
            level=int(row.get("level") or 0),
            part_name=row.get("part_name") or "",
            description=row.get("description") or "",
            ref_no=row.get("ref_no") or "",
            type1=row.get("type1") or "",
            type_note=row.get("type_note") or "",
            official_vendor=row.get("official_vendor") or "",
            quantity=quantity,
            unit_price=unit_price,
            amount=amount,
            price_missing=price_missing,
            vendor_name=row.get("vendor_name") or "",
            vendor_contact=row.get("vendor_contact") or "",
            vendor_phone=row.get("vendor_phone") or "",
            remark=row.get("remark") or "",
            image=image,
        )

    locked.status = BomSmartImport.Status.CONFIRMED
    locked.result_bom = bom
    locked.confirmed_at = timezone.now()
    locked.save(
        update_fields=["status", "result_bom", "confirmed_at", "updated_at"]
    )

    actor_id = getattr(actor, "id", None)
    transaction.on_commit(lambda: enqueue_bom_document_generation(bom.id, actor_id))
    return (
        Bom.objects.filter(pk=bom.pk)
        .prefetch_related("items", "items__image")
        .select_related("order")
        .first()
    )


def cancelBomSmartImport(*, job: BomSmartImport) -> BomSmartImport:
    if job.status == BomSmartImport.Status.CONFIRMED:
        raise BomSmartExtractError("BOM_SMART_BAD_STATE", "已确认任务不可取消")
    job.status = BomSmartImport.Status.CANCELLED
    job.save(update_fields=["status", "updated_at"])
    return job


def retryBomSmartImport(*, job: BomSmartImport) -> BomSmartImport:
    if job.status not in (
        BomSmartImport.Status.FAILED,
        BomSmartImport.Status.CANCELLED,
    ):
        raise BomSmartExtractError("BOM_SMART_BAD_STATE", "仅失败或已取消任务可重试")
    job.status = BomSmartImport.Status.PENDING
    job.error = ""
    job.save(update_fields=["status", "error", "updated_at"])
    enqueue_bom_smart_import(job.id)
    return job
