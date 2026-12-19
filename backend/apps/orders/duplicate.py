"""Duplicate an order (返单): new header fields + copy stage folders/attachments."""
from __future__ import annotations

import logging
import os

from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone

from apps.orders.models import Order, OrderStageTransition, StageAttachment, StageFolder
from apps.orders.services import recordStageTransition

logger = logging.getLogger(__name__)

REVIEW_REQUIRED_STAGES = {
    Order.Stage.PURCHASE,
    Order.Stage.WAREHOUSE,
    Order.Stage.PRODUCTION,
    Order.Stage.SHIPPING,
}


def _readFieldBytes(file_field) -> bytes | None:
    if not file_field:
        return None
    try:
        file_field.open("rb")
        data = file_field.read()
        file_field.close()
    except Exception:
        logger.warning("order duplicate: read storage file failed name=%s", getattr(file_field, "name", ""), exc_info=True)
        return None
    return data or None


def _basename(file_field) -> str:
    name = getattr(file_field, "name", "") or "file.bin"
    return os.path.basename(name) or "file.bin"


def _copyFileField(src_field, dest_instance, attr: str) -> bool:
    data = _readFieldBytes(src_field)
    if data is None:
        return False
    getattr(dest_instance, attr).save(_basename(src_field), ContentFile(data), save=False)
    return True


def _reviewStatusForStage(stage: str) -> str:
    if stage in REVIEW_REQUIRED_STAGES:
        return StageAttachment.ReviewStatus.PENDING
    return StageAttachment.ReviewStatus.NONE


def _copyFolders(*, source: Order, dest: Order, user) -> dict[int, StageFolder]:
    """Copy folder tree; return map old_folder_id -> new StageFolder."""
    folders = list(StageFolder.objects.filter(order=source).order_by("id"))
    mapping: dict[int, StageFolder] = {}
    pending = list(folders)
    # Parents before children; retry until empty or stuck.
    while pending:
        progress = False
        next_pending = []
        for folder in pending:
            parent_id = folder.parent_id
            if parent_id is not None and parent_id not in mapping:
                next_pending.append(folder)
                continue
            new_folder = StageFolder.objects.create(
                order=dest,
                stage=folder.stage,
                name=folder.name,
                parent=mapping.get(parent_id) if parent_id else None,
                created_by=user,
            )
            mapping[folder.id] = new_folder
            progress = True
        if not progress:
            logger.error(
                "order duplicate: folder tree cycle or orphan source=%s pending=%s",
                source.id,
                [f.id for f in next_pending],
            )
            break
        pending = next_pending
    return mapping


def _copyAttachments(*, source: Order, dest: Order, user, folder_map: dict[int, StageFolder]) -> int:
    copied = 0
    attachments = StageAttachment.objects.filter(order=source).order_by("id")
    for src in attachments:
        new_folder = folder_map.get(src.folder_id) if src.folder_id else None
        conversion_status = src.conversion_status or StageAttachment.ConversionStatus.NOT_REQUIRED
        has_preview = bool(src.preview_pdf)
        if (
            conversion_status
            in (
                StageAttachment.ConversionStatus.PENDING,
                StageAttachment.ConversionStatus.PROCESSING,
                StageAttachment.ConversionStatus.FAILED,
            )
            and not has_preview
        ):
            # Avoid re-enqueue storms: mark not_required if no preview to copy.
            conversion_status = StageAttachment.ConversionStatus.NOT_REQUIRED

        dest_att = StageAttachment(
            order=dest,
            stage=src.stage,
            folder=new_folder,
            original_name=src.original_name,
            file_size=src.file_size,
            is_image=src.is_image,
            display_zone=src.display_zone,
            conversion_status=conversion_status,
            conversion_error="",
            review_status=_reviewStatusForStage(src.stage),
            reject_reason="",
            reviewed_by=None,
            reviewed_at=None,
            uploaded_by=user,
        )
        if not _copyFileField(src.file, dest_att, "file"):
            logger.warning(
                "order duplicate: skip attachment missing file source_att=%s",
                src.id,
            )
            continue
        if has_preview:
            if not _copyFileField(src.preview_pdf, dest_att, "preview_pdf"):
                dest_att.preview_pdf = None
                if conversion_status == StageAttachment.ConversionStatus.DONE:
                    dest_att.conversion_status = StageAttachment.ConversionStatus.NOT_REQUIRED
        if dest_att.file_size is None and dest_att.file:
            try:
                dest_att.file_size = dest_att.file.size
            except Exception:
                pass
        dest_att.save()
        copied += 1
    return copied


@transaction.atomic
def duplicateOrder(*, source: Order, user, validated: dict) -> Order:
    """Create a new order from validated create fields and copy stage files from source.

    Does not call syncOrderStageFromUpload — current_stage stays ORDER.
    """
    order_type = validated.get("order_type") or source.order_type or Order.OrderType.PRODUCTION
    order = Order.objects.create(
        order_no=validated["order_no"],
        name=validated["name"],
        customer=validated["customer"],
        end_customer=validated.get("end_customer"),
        requirement=validated.get("requirement") or "",
        delivery_date=validated["delivery_date"],
        product=source.product,
        quantity=source.quantity,
        remark=source.remark or "",
        image_html=source.image_html or "",
        current_stage=Order.Stage.ORDER,
        order_type=order_type,
        start_date=timezone.localdate(),
        created_by=user,
    )
    recordStageTransition(
        order=order,
        from_stage="",
        to_stage=order.current_stage,
        kind=OrderStageTransition.Kind.CREATE,
        actor=user,
    )
    folder_map = _copyFolders(source=source, dest=order, user=user)
    _copyAttachments(source=source, dest=order, user=user, folder_map=folder_map)
    from apps.orders.cover_thumb import syncOrderCoverThumb

    syncOrderCoverThumb(order)
    return order
