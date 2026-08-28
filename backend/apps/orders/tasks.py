import logging
import os

from django.db import transaction

from apps.common.gotenberg_convert import convert_to_pdf, is_convertible_filename, save_preview_pdf
from apps.common.oss_storage import cleanupTempPath, materializeStorageFile
from apps.orders.models import StageAttachment

logger = logging.getLogger(__name__)


def convert_attachment_to_pdf(attachment_id: int) -> None:
    """Idempotent PDF preview conversion for a stage attachment."""
    temp_path = None
    is_temporary = False
    with transaction.atomic():
        attachment = (
            StageAttachment.objects.select_for_update()
            .filter(pk=attachment_id)
            .first()
        )
        if attachment is None:
            logger.info("PDF convert skip: attachment %s missing", attachment_id)
            return

        if attachment.conversion_status == StageAttachment.ConversionStatus.DONE and attachment.preview_pdf:
            return

        if attachment.conversion_status not in (
            StageAttachment.ConversionStatus.PENDING,
            StageAttachment.ConversionStatus.FAILED,
            StageAttachment.ConversionStatus.PROCESSING,
        ):
            return

        if not is_convertible_filename(attachment.original_name):
            attachment.conversion_status = StageAttachment.ConversionStatus.NOT_REQUIRED
            attachment.conversion_error = ""
            attachment.save(update_fields=["conversion_status", "conversion_error"])
            return

        if not attachment.file:
            attachment.conversion_status = StageAttachment.ConversionStatus.FAILED
            attachment.conversion_error = "源文件不存在"
            attachment.save(update_fields=["conversion_status", "conversion_error"])
            return

        try:
            file_path, is_temporary = materializeStorageFile(attachment.file)
            temp_path = file_path if is_temporary else None
        except FileNotFoundError:
            attachment.conversion_status = StageAttachment.ConversionStatus.FAILED
            attachment.conversion_error = "源文件不存在"
            attachment.save(update_fields=["conversion_status", "conversion_error"])
            return

        attachment.conversion_status = StageAttachment.ConversionStatus.PROCESSING
        attachment.conversion_error = ""
        attachment.save(update_fields=["conversion_status", "conversion_error"])
        original_name = attachment.original_name

    try:
        pdf_bytes = convert_to_pdf(file_path, original_name)
    except Exception as exc:
        logger.exception("PDF convert unexpected error attachment=%s", attachment_id)
        _mark_failed(attachment_id, str(exc)[:480])
        cleanupTempPath(temp_path or "", bool(temp_path))
        return

    if not pdf_bytes:
        _mark_failed(attachment_id, "预览转换失败")
        cleanupTempPath(temp_path or "", bool(temp_path))
        return

    with transaction.atomic():
        attachment = (
            StageAttachment.objects.select_for_update()
            .filter(pk=attachment_id)
            .first()
        )
        if attachment is None:
            logger.info("PDF convert abort after convert: attachment %s deleted", attachment_id)
            cleanupTempPath(temp_path or "", bool(temp_path))
            return
        if not attachment.file:
            logger.info("PDF convert abort: source missing for attachment %s", attachment_id)
            cleanupTempPath(temp_path or "", bool(temp_path))
            return
        try:
            save_preview_pdf(attachment, pdf_bytes)
            attachment.conversion_status = StageAttachment.ConversionStatus.DONE
            attachment.conversion_error = ""
            attachment.save(update_fields=["conversion_status", "conversion_error", "preview_pdf"])
        except Exception as exc:
            logger.exception("PDF convert save failed attachment=%s", attachment_id)
            attachment.conversion_status = StageAttachment.ConversionStatus.FAILED
            attachment.conversion_error = str(exc)[:480]
            attachment.save(update_fields=["conversion_status", "conversion_error"])
        finally:
            cleanupTempPath(temp_path or "", bool(temp_path))


def _mark_failed(attachment_id: int, error: str) -> None:
    updated = StageAttachment.objects.filter(pk=attachment_id).update(
        conversion_status=StageAttachment.ConversionStatus.FAILED,
        conversion_error=error[:480],
    )
    if not updated:
        logger.info("PDF convert fail mark skipped: attachment %s missing", attachment_id)


def enqueue_attachment_pdf_conversion(attachment_id: int) -> None:
    import django_rq
    from rq import Retry

    queue = django_rq.get_queue("pdf")
    queue.enqueue(
        convert_attachment_to_pdf,
        attachment_id,
        job_timeout=300,
        result_ttl=3600,
        failure_ttl=86400,
        retry=Retry(max=2, interval=[15, 45]),
    )


def copy_pdf_preview(attachment_id: int) -> None:
    """Copy native PDF into preview_pdf for signed preview delivery."""
    with transaction.atomic():
        attachment = (
            StageAttachment.objects.select_for_update()
            .filter(pk=attachment_id)
            .first()
        )
        if attachment is None or not attachment.file:
            return
        if attachment.preview_pdf:
            return
        if not (attachment.original_name or "").lower().endswith(".pdf"):
            return
        try:
            with attachment.file.open("rb") as fh:
                pdf_bytes = fh.read()
        except Exception:
            logger.exception("PDF preview copy read failed attachment=%s", attachment_id)
            return
        save_preview_pdf(attachment, pdf_bytes)
        attachment.conversion_status = StageAttachment.ConversionStatus.DONE
        attachment.conversion_error = ""
        attachment.save(update_fields=["conversion_status", "conversion_error", "preview_pdf"])


def enqueue_pdf_preview_copy(attachment_id: int) -> None:
    import django_rq

    queue = django_rq.get_queue("pdf")
    queue.enqueue(copy_pdf_preview, attachment_id, job_timeout=300)
