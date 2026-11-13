"""Create / run purchase PO extract jobs for stage attachments."""
from __future__ import annotations

import hashlib
import logging

from django.db import transaction
from django.utils import timezone

from apps.common.oss_storage import cleanupTempPath, materializeStorageFile
from apps.orders.extractors import PurchasePoExtractError, extractPurchasePoFromXlsx
from apps.orders.models import (
    Order,
    PurchasePoExtract,
    PurchasePoLine,
    StageAttachment,
)

logger = logging.getLogger(__name__)

EXTRACT_ZONES = {
    StageAttachment.DisplayZone.PANEL,
    StageAttachment.DisplayZone.BOM,
}


def isPurchasePoExtractCandidate(attachment: StageAttachment) -> bool:
    if attachment.stage != Order.Stage.PURCHASE:
        return False
    if attachment.display_zone not in EXTRACT_ZONES:
        return False
    name = (attachment.original_name or "").lower()
    return name.endswith(".xlsx")


def sha256OfAttachmentFile(attachment: StageAttachment) -> str:
    digest = hashlib.sha256()
    attachment.file.open("rb")
    try:
        while True:
            chunk = attachment.file.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    finally:
        try:
            attachment.file.close()
        except Exception:
            pass
    return digest.hexdigest()


def schedulePurchasePoExtract(attachment_id: int) -> None:
    """Idempotent entry after upload commit: dedupe or enqueue."""
    attachment = (
        StageAttachment.objects.select_related("order")
        .filter(pk=attachment_id)
        .first()
    )
    if attachment is None or not isPurchasePoExtractCandidate(attachment):
        return
    if not attachment.file:
        return
    if PurchasePoExtract.objects.filter(attachment_id=attachment_id).exists():
        return

    try:
        file_sha = sha256OfAttachmentFile(attachment)
    except Exception:
        logger.exception("purchase po sha256 failed attachment=%s", attachment_id)
        PurchasePoExtract.objects.create(
            order_id=attachment.order_id,
            attachment=attachment,
            file_sha256="",
            status=PurchasePoExtract.Status.FAILED,
            error="无法读取文件计算哈希",
        )
        return

    existing_done = (
        PurchasePoExtract.objects.filter(
            order_id=attachment.order_id,
            file_sha256=file_sha,
            status=PurchasePoExtract.Status.DONE,
        )
        .exclude(attachment_id=attachment_id)
        .first()
    )
    if existing_done is not None:
        PurchasePoExtract.objects.create(
            order_id=attachment.order_id,
            attachment=attachment,
            file_sha256=file_sha,
            po_no=existing_done.po_no,
            supplier_name=existing_done.supplier_name,
            effective_date=existing_done.effective_date,
            currency=existing_done.currency,
            payment_term=existing_done.payment_term,
            pr_no=existing_done.pr_no,
            status=PurchasePoExtract.Status.SKIPPED_DUPLICATE,
            error="",
            extracted_at=timezone.now(),
        )
        return

    extract = PurchasePoExtract.objects.create(
        order_id=attachment.order_id,
        attachment=attachment,
        file_sha256=file_sha,
        status=PurchasePoExtract.Status.PENDING,
    )
    enqueue_purchase_po_extract(extract.id)


def enqueue_purchase_po_extract(extract_id: int) -> None:
    import django_rq
    from rq import Retry

    queue = django_rq.get_queue("archive")
    queue.enqueue(
        run_purchase_po_extract,
        extract_id,
        job_timeout=300,
        result_ttl=3600,
        failure_ttl=86400,
        retry=Retry(max=2, interval=[15, 45]),
    )


def backfillPurchasePoExtractsForOrder(order_id: int) -> dict:
    """Queue extract for existing purchase panel/bom xlsx that are missing or failed."""
    queued = 0
    skipped = 0
    failed_reset = 0

    attachments = (
        StageAttachment.objects.filter(
            order_id=order_id,
            stage=Order.Stage.PURCHASE,
            display_zone__in=EXTRACT_ZONES,
        )
        .order_by("id")
    )
    for attachment in attachments:
        if not (attachment.original_name or "").lower().endswith(".xlsx"):
            continue
        extract = (
            PurchasePoExtract.objects.filter(attachment_id=attachment.id)
            .only("id", "status")
            .first()
        )
        if extract is None:
            try:
                schedulePurchasePoExtract(attachment.id)
                # schedule may create skipped_duplicate without enqueue, or pending+enqueue
                created = PurchasePoExtract.objects.filter(attachment_id=attachment.id).first()
                if created is None:
                    skipped += 1
                elif created.status == PurchasePoExtract.Status.SKIPPED_DUPLICATE:
                    skipped += 1
                elif created.status == PurchasePoExtract.Status.FAILED:
                    skipped += 1
                else:
                    queued += 1
            except Exception:
                logger.exception(
                    "purchase po backfill schedule failed attachment=%s",
                    attachment.id,
                )
                skipped += 1
            continue

        if extract.status == PurchasePoExtract.Status.FAILED:
            extract.status = PurchasePoExtract.Status.PENDING
            extract.error = ""
            extract.save(update_fields=["status", "error", "updated_at"])
            try:
                enqueue_purchase_po_extract(extract.id)
                failed_reset += 1
                queued += 1
            except Exception:
                logger.exception(
                    "purchase po backfill requeue failed extract=%s",
                    extract.id,
                )
                skipped += 1
            continue

        skipped += 1

    return {
        "queued": queued,
        "skipped": skipped,
        "failed_reset": failed_reset,
    }


def run_purchase_po_extract(extract_id: int) -> dict:
    extract = (
        PurchasePoExtract.objects.select_related("attachment", "order")
        .filter(pk=extract_id)
        .first()
    )
    if extract is None:
        return {"ok": False, "code": "NOT_FOUND"}
    if extract.status == PurchasePoExtract.Status.SKIPPED_DUPLICATE:
        return {"ok": True, "skipped": True}
    if extract.status == PurchasePoExtract.Status.DONE and extract.lines.exists():
        return {"ok": True, "already_done": True}

    # race: another attachment finished same hash while we were queued
    if extract.file_sha256:
        other = (
            PurchasePoExtract.objects.filter(
                order_id=extract.order_id,
                file_sha256=extract.file_sha256,
                status=PurchasePoExtract.Status.DONE,
            )
            .exclude(pk=extract.id)
            .first()
        )
        if other is not None:
            extract.status = PurchasePoExtract.Status.SKIPPED_DUPLICATE
            extract.po_no = other.po_no
            extract.supplier_name = other.supplier_name
            extract.effective_date = other.effective_date
            extract.currency = other.currency
            extract.payment_term = other.payment_term
            extract.pr_no = other.pr_no
            extract.error = ""
            extract.extracted_at = timezone.now()
            extract.save(
                update_fields=[
                    "status",
                    "po_no",
                    "supplier_name",
                    "effective_date",
                    "currency",
                    "payment_term",
                    "pr_no",
                    "error",
                    "extracted_at",
                    "updated_at",
                ]
            )
            return {"ok": True, "skipped": True}

    attachment = extract.attachment
    if attachment is None or not attachment.file:
        extract.status = PurchasePoExtract.Status.FAILED
        extract.error = "源文件不存在"
        extract.save(update_fields=["status", "error", "updated_at"])
        return {"ok": False, "code": "NO_FILE"}

    extract.status = PurchasePoExtract.Status.PROCESSING
    extract.error = ""
    extract.save(update_fields=["status", "error", "updated_at"])

    temp_path = None
    is_temp = False
    try:
        path, is_temp = materializeStorageFile(attachment.file)
        temp_path = path if is_temp else None
        draft = extractPurchasePoFromXlsx(path)
        with transaction.atomic():
            locked = PurchasePoExtract.objects.select_for_update().get(pk=extract_id)
            locked.lines.all().delete()
            locked.po_no = (draft.po_no or "")[:80]
            locked.supplier_name = (draft.supplier_name or "")[:200]
            locked.effective_date = draft.effective_date
            locked.currency = (draft.currency or "")[:16]
            locked.payment_term = (draft.payment_term or "")[:120]
            locked.pr_no = (draft.pr_no or "")[:80]
            locked.status = PurchasePoExtract.Status.DONE
            locked.error = ""
            locked.extracted_at = timezone.now()
            locked.save()
            PurchasePoLine.objects.bulk_create(
                [
                    PurchasePoLine(
                        extract=locked,
                        line_no=line.line_no,
                        product=line.product,
                        description=line.description,
                        attr_text=line.attr_text,
                        supplier_pn=line.supplier_pn,
                        unit=line.unit,
                        quantity=line.quantity,
                        unit_price=line.unit_price,
                        amount=line.amount,
                        delivery_date=line.delivery_date,
                    )
                    for line in draft.lines
                ]
            )
        return {"ok": True, "lines": len(draft.lines)}
    except PurchasePoExtractError as exc:
        logger.warning(
            "purchase po extract failed extract=%s code=%s msg=%s",
            extract_id,
            exc.code,
            exc.message,
        )
        PurchasePoExtract.objects.filter(pk=extract_id).update(
            status=PurchasePoExtract.Status.FAILED,
            error=f"{exc.code}: {exc.message}"[:480],
        )
        return {"ok": False, "code": exc.code, "message": exc.message}
    except Exception as exc:
        logger.exception("purchase po extract unexpected extract=%s", extract_id)
        PurchasePoExtract.objects.filter(pk=extract_id).update(
            status=PurchasePoExtract.Status.FAILED,
            error=str(exc)[:480],
        )
        return {"ok": False, "code": "UNEXPECTED"}
    finally:
        cleanupTempPath(temp_path or "", bool(temp_path))
