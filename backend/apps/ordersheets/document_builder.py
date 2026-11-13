"""Fill Ordersheet xlsx from Ordersheet data and attach to order stage."""
from __future__ import annotations

import logging
import re
from copy import copy
from io import BytesIO
from pathlib import Path

from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone
from openpyxl.drawing.image import Image as XLImage
from openpyxl.utils.cell import coordinate_to_tuple

from apps.common.oss_storage import cleanupTempPath, materializeStorageFile, scheduleStorageDeletesAfterCommit
from apps.orders.models import Order, StageAttachment
from apps.orders.tasks import enqueue_attachment_pdf_conversion
from apps.ordersheets.models import Ordersheet

logger = logging.getLogger(__name__)

TEMPLATE_DIR = Path(__file__).resolve().parent / "templates" / "xlsx"
ORDERSHEET_TEMPLATE = "ordersheet_template.xlsx"

FIRST_DATA_ROW = 5
# After cleaning template (1 prototype row), Design Issue label is row 7, content 8-10
DESIGN_LABEL_ROW_TEMPLATE = 7
DESIGN_CONTENT_START_TEMPLATE = 8
DESIGN_CONTENT_END_TEMPLATE = 10
LAST_COL = 9

IMAGE_COL_WIDTH_PX = 140
IMAGE_MAX_HEIGHT_PX = 90
IMAGE_MAX_COUNT = 100
DEFAULT_ROW_HEIGHT = 60


def _safeName(text: str, max_len: int = 40) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]+', " ", (text or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:max_len] or "Ordersheet"


def buildDocumentFilename(ordersheet: Ordersheet) -> str:
    d = ordersheet.order_date or timezone.localdate()
    date_part = d.strftime("%Y%m%d")
    order_no = _safeName(ordersheet.order.order_no if ordersheet.order_id else "ORDER", 24)
    return f"{order_no} Ordersheet {date_part}.xlsx"


def _loadTemplate():
    import openpyxl

    path = TEMPLATE_DIR / ORDERSHEET_TEMPLATE
    if not path.is_file():
        raise FileNotFoundError(f"Template missing: {path}")
    wb = openpyxl.load_workbook(path)
    for ws in wb.worksheets:
        ws._images = []
        if hasattr(ws, "_drawing"):
            ws._drawing = None
    return wb


def _cleanCellText(value):
    if value is None or not isinstance(value, str):
        return value
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

    return ILLEGAL_CHARACTERS_RE.sub("", value)


def _set(ws, coord, value):
    if isinstance(value, str):
        value = _cleanCellText(value)
    cell = ws[coord]
    if type(cell).__name__ == "MergedCell":
        row, col = coordinate_to_tuple(coord)
        for merged in ws.merged_cells.ranges:
            if merged.min_row <= row <= merged.max_row and merged.min_col <= col <= merged.max_col:
                ws.cell(merged.min_row, merged.min_col).value = value
                return
        return
    cell.value = value


def _merge(ws, ref: str):
    existing = {str(r) for r in ws.merged_cells.ranges}
    if ref in existing:
        return
    try:
        ws.merge_cells(ref)
    except Exception:
        logger.debug("merge skip %s", ref, exc_info=True)


def _unmergeFromRow(ws, start_row: int):
    refs = [
        str(rng)
        for rng in list(ws.merged_cells.ranges)
        if rng.max_row >= start_row
    ]
    for ref in refs:
        try:
            ws.unmerge_cells(ref)
        except Exception:
            logger.debug("unmerge skip %s", ref, exc_info=True)


def _copyRowStyle(ws, src_row: int, dest_row: int):
    for col in range(1, LAST_COL + 1):
        src = ws.cell(src_row, col)
        dest = ws.cell(dest_row, col)
        if src.has_style:
            dest._style = copy(src._style)
        dest.number_format = src.number_format
        if src.alignment:
            dest.alignment = copy(src.alignment)
        if src.border:
            dest.border = copy(src.border)
        if src.fill:
            dest.fill = copy(src.fill)
        if src.font:
            dest.font = copy(src.font)
    src_height = ws.row_dimensions[src_row].height
    if src_height:
        ws.row_dimensions[dest_row].height = src_height


def _ensureItemRows(ws, item_count: int) -> tuple[int, int, int]:
    """Expand prototype data row. Return (last_data_row, design_label_row, design_content_start)."""
    count = max(item_count, 1)
    extra = count - 1
    if extra > 0:
        _unmergeFromRow(ws, FIRST_DATA_ROW)
        ws.insert_rows(FIRST_DATA_ROW + 1, amount=extra)
        for offset in range(count):
            dest = FIRST_DATA_ROW + offset
            if offset > 0:
                _copyRowStyle(ws, FIRST_DATA_ROW, dest)
                ws.row_dimensions[dest].height = DEFAULT_ROW_HEIGHT
            _merge(ws, f"B{dest}:C{dest}")
            _merge(ws, f"H{dest}:I{dest}")
    else:
        _merge(ws, f"B{FIRST_DATA_ROW}:C{FIRST_DATA_ROW}")
        _merge(ws, f"H{FIRST_DATA_ROW}:I{FIRST_DATA_ROW}")

    last_data = FIRST_DATA_ROW + count - 1
    shift = extra
    design_label = DESIGN_LABEL_ROW_TEMPLATE + shift
    design_start = DESIGN_CONTENT_START_TEMPLATE + shift
    design_end = DESIGN_CONTENT_END_TEMPLATE + shift
    _merge(ws, f"A{design_label}:I{design_label}")
    _merge(ws, f"A{design_start}:I{design_end}")
    return last_data, design_label, design_start


def _writeItemImages(ws, items, first_data_row: int) -> list[tuple[str, bool]]:
    temps: list[tuple[str, bool]] = []
    written = 0
    for idx, item in enumerate(items):
        if written >= IMAGE_MAX_COUNT:
            break
        if not getattr(item, "image_id", None) or not item.image or not item.image.file:
            continue
        try:
            path, is_temp = materializeStorageFile(item.image.file)
        except Exception:
            logger.exception("materialize ordersheet image failed item=%s", item.id)
            continue
        temps.append((path, is_temp))
        try:
            img = XLImage(path)
            w, h = float(img.width or 1), float(img.height or 1)
            scale = min(IMAGE_COL_WIDTH_PX / w, IMAGE_MAX_HEIGHT_PX / h)
            img.width = int(w * scale)
            img.height = int(h * scale)
            row = first_data_row + idx
            ws.add_image(img, f"D{row}")
            ws.row_dimensions[row].height = DEFAULT_ROW_HEIGHT
            written += 1
        except Exception:
            logger.exception("embed ordersheet image failed item=%s", item.id)
    return temps


def renderOrdersheetWorkbook(ordersheet: Ordersheet) -> tuple[str, bytes]:
    wb = _loadTemplate()
    ws = wb.active
    items = list(ordersheet.items.select_related("image").all())
    item_count = max(len(items), 1)

    last_data, design_label, design_start = _ensureItemRows(ws, item_count)

    _set(ws, "D2", ordersheet.customer_display or "")
    _set(ws, "E2", ordersheet.order.order_no if ordersheet.order_id else "")
    if ordersheet.order_date:
        _set(ws, "F2", ordersheet.order_date)
        ws["F2"].number_format = "yyyy-mm-dd"
    else:
        _set(ws, "F2", None)
    if ordersheet.export_date:
        _set(ws, "G2", ordersheet.export_date)
        ws["G2"].number_format = "yyyy-mm-dd"
    else:
        _set(ws, "G2", None)
    _set(ws, "H2", ordersheet.note or "")
    _merge(ws, "H2:I2")

    for idx in range(item_count):
        row = FIRST_DATA_ROW + idx
        item = items[idx] if idx < len(items) else None
        _set(ws, f"A{row}", idx + 1 if item else None)
        if item:
            _set(ws, f"B{row}", item.description or "")
            _set(ws, f"E{row}", item.model_no or "")
            _set(ws, f"F{row}", float(item.quantity or 0) or None)
            spare = float(item.spare_quantity or 0)
            _set(ws, f"G{row}", spare if spare else None)
            _set(ws, f"H{row}", item.note_link or "")
        else:
            for col in ("B", "E", "F", "G", "H"):
                _set(ws, f"{col}{row}", None)
        _merge(ws, f"B{row}:C{row}")
        _merge(ws, f"H{row}:I{row}")
        ws.row_dimensions[row].height = DEFAULT_ROW_HEIGHT

    if not (ws[f"A{design_label}"].value or "").strip():
        _set(ws, f"A{design_label}", "Design Issue")
    _set(ws, f"A{design_start}", ordersheet.design_issue or "")

    last_print = design_start + 2
    try:
        ws.print_area = None
    except Exception:
        pass
    ws.print_area = f"A1:I{last_print}"

    temps = _writeItemImages(ws, items, FIRST_DATA_ROW)
    buf = BytesIO()
    try:
        wb.save(buf)
    finally:
        for path, is_temp in temps:
            cleanupTempPath(path, is_temp)
    return buildDocumentFilename(ordersheet), buf.getvalue()


def _deletePreviousGenerated(ordersheet: Ordersheet):
    marker = f"[ordersheet:{ordersheet.id}]"
    qs = StageAttachment.objects.filter(
        order_id=ordersheet.order_id,
        stage=Order.Stage.ORDER,
        display_zone=StageAttachment.DisplayZone.ORDERSHEET,
        original_name__contains=marker,
    )
    storage_names = []
    ids = []
    for att in qs:
        ids.append(att.id)
        if att.file:
            storage_names.append(att.file.name)
        if att.preview_pdf:
            storage_names.append(att.preview_pdf.name)
    if ids:
        StageAttachment.objects.filter(id__in=ids).delete()
        scheduleStorageDeletesAfterCommit(storage_names)


def generateAndAttachOrdersheetDocument(
    ordersheet_id: int, user_id: int | None
) -> list[int]:
    from django.contrib.auth import get_user_model

    User = get_user_model()
    ordersheet = (
        Ordersheet.objects.select_related("order", "order__customer", "order__end_customer")
        .prefetch_related("items", "items__image")
        .filter(pk=ordersheet_id)
        .first()
    )
    if ordersheet is None:
        logger.warning("generate ordersheet skip: %s missing", ordersheet_id)
        return []

    ordersheet.generation_status = Ordersheet.GenerationStatus.PROCESSING
    ordersheet.generation_error = ""
    ordersheet.save(update_fields=["generation_status", "generation_error", "updated_at"])

    user = None
    if user_id:
        user = User.objects.filter(pk=user_id).first()
    if user is None:
        user = ordersheet.created_by
    if user is None:
        user = User.objects.filter(role="admin").order_by("id").first()
    if user is None:
        ordersheet.generation_status = Ordersheet.GenerationStatus.FAILED
        ordersheet.generation_error = "无可用上传用户"
        ordersheet.save(update_fields=["generation_status", "generation_error", "updated_at"])
        return []

    try:
        filename, content = renderOrdersheetWorkbook(ordersheet)
        attachment_ids = []
        with transaction.atomic():
            _deletePreviousGenerated(ordersheet)
            marked = filename.replace(".xlsx", f" [ordersheet:{ordersheet.id}].xlsx")
            att = StageAttachment(
                order=ordersheet.order,
                stage=Order.Stage.ORDER,
                original_name=marked,
                is_image=False,
                display_zone=StageAttachment.DisplayZone.ORDERSHEET,
                conversion_status=StageAttachment.ConversionStatus.PENDING,
                uploaded_by=user,
            )
            att.file.save(marked, ContentFile(content), save=False)
            att.save()
            attachment_ids.append(att.id)

        for att_id in attachment_ids:
            try:
                enqueue_attachment_pdf_conversion(att_id)
            except Exception:
                logger.exception("enqueue pdf failed attachment=%s", att_id)

        ordersheet.generation_status = Ordersheet.GenerationStatus.DONE
        ordersheet.generation_error = ""
        ordersheet.save(update_fields=["generation_status", "generation_error", "updated_at"])
        return attachment_ids
    except Exception as exc:
        logger.exception("generate ordersheet document failed id=%s", ordersheet_id)
        ordersheet.generation_status = Ordersheet.GenerationStatus.FAILED
        ordersheet.generation_error = str(exc)[:480]
        ordersheet.save(update_fields=["generation_status", "generation_error", "updated_at"])
        return []
