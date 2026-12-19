"""Fill Ordersheet xlsx from Ordersheet data and attach to order stage."""
from __future__ import annotations

import logging
import math
import re
from copy import copy
from io import BytesIO
from pathlib import Path

from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone
from openpyxl.drawing.image import Image as XLImage
from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, OneCellAnchor
from openpyxl.drawing.xdr import XDRPositiveSize2D
from openpyxl.styles import Alignment
from openpyxl.utils.cell import coordinate_to_tuple
from openpyxl.utils.units import pixels_to_EMU

from apps.common.oss_storage import cleanupTempPath, materializeStorageFile, scheduleStorageDeletesAfterCommit
from apps.orders.models import Order, StageAttachment
from apps.orders.tasks import enqueue_attachment_pdf_conversion
from apps.ordersheets.models import Ordersheet
from apps.ordersheets.serializers import defaultCustomerName, defaultEndCustomerName

logger = logging.getLogger(__name__)

TEMPLATE_DIR = Path(__file__).resolve().parent / "templates" / "xlsx"
ORDERSHEET_TEMPLATE = "ordersheet_template.xlsx"

FIRST_DATA_ROW = 6
SUM_ROW_TEMPLATE = 8
DESIGN_LABEL_ROW_TEMPLATE = 9
DESIGN_CONTENT_ROW_TEMPLATE = 10
LAST_COL = 9

IMAGE_COL_WIDTH_PX = 280
IMAGE_MAX_HEIGHT_PX = 220
IMAGE_MAX_COUNT = 100
DEFAULT_ROW_HEIGHT = 60
IMAGE_COL_INDEX = 2  # column C, 0-based
DESIGN_ISSUE_CHARS_PER_LINE = 80
DESIGN_ISSUE_LINE_HEIGHT = 15
DESIGN_ISSUE_MIN_HEIGHT = 45
DESIGN_ISSUE_MAX_HEIGHT = 300


def _fitDesignIssueRow(ws, row_1based: int, text: str) -> None:
    """Wrap Design Issue text and raise row height so long content is not clipped."""
    cell = ws.cell(row_1based, 1)
    cell.alignment = Alignment(wrap_text=True, vertical="top", horizontal="left")
    raw = text or ""
    end_row = row_1based
    for merged in ws.merged_cells.ranges:
        if (
            merged.min_row <= row_1based <= merged.max_row
            and merged.min_col <= 1 <= merged.max_col
        ):
            end_row = merged.max_row
            break
    span = max(1, end_row - row_1based + 1)
    if not raw.strip():
        for row in range(row_1based, end_row + 1):
            ws.row_dimensions[row].height = DESIGN_ISSUE_MIN_HEIGHT / span
        return
    lines = 0
    for part in raw.splitlines() or [""]:
        chunk = part.strip() or " "
        lines += max(1, math.ceil(len(chunk) / DESIGN_ISSUE_CHARS_PER_LINE))
    height = min(
        max(DESIGN_ISSUE_MIN_HEIGHT, lines * DESIGN_ISSUE_LINE_HEIGHT),
        DESIGN_ISSUE_MAX_HEIGHT,
    )
    per_row = height / span
    for row in range(row_1based, end_row + 1):
        ws.row_dimensions[row].height = per_row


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
    """Expand prototype data row. Return (last_data_row, sum_row, design_label_row)."""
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
            _merge(ws, f"D{dest}:E{dest}")
    else:
        _merge(ws, f"D{FIRST_DATA_ROW}:E{FIRST_DATA_ROW}")

    last_data = FIRST_DATA_ROW + count - 1
    shift = extra
    sum_row = SUM_ROW_TEMPLATE + shift
    design_label = DESIGN_LABEL_ROW_TEMPLATE + shift
    design_content = DESIGN_CONTENT_ROW_TEMPLATE + shift
    _merge(ws, f"A{design_label}:I{design_label}")
    _merge(ws, f"A{design_content}:I{design_content}")
    return last_data, sum_row, design_label


def _itemImages(item):
    images = []
    if getattr(item, "image_id", None) and item.image and item.image.file:
        images.append(item.image)
    for link in getattr(item, "extra_images", []).all() if hasattr(item, "extra_images") else []:
        if link.image_id and link.image and link.image.file:
            images.append(link.image)
    return images


def _scaleEmbedSize(width: float, height: float) -> tuple[int, int]:
    """Keep original pixels unless either side exceeds the embed cap."""
    w, h = float(width or 1), float(height or 1)
    scale = min(IMAGE_COL_WIDTH_PX / w, IMAGE_MAX_HEIGHT_PX / h, 1.0)
    return max(1, int(w * scale)), max(1, int(h * scale))


def _addImageWithOffset(ws, img: XLImage, row_1based: int, col_off_px: int = 0) -> None:
    marker = AnchorMarker(
        col=IMAGE_COL_INDEX,
        colOff=pixels_to_EMU(max(0, col_off_px)),
        row=row_1based - 1,
        rowOff=0,
    )
    img.anchor = OneCellAnchor(
        _from=marker,
        ext=XDRPositiveSize2D(pixels_to_EMU(img.width), pixels_to_EMU(img.height)),
    )
    ws.add_image(img)


def _writeItemImages(ws, items, first_data_row: int) -> list[tuple[str, bool]]:
    temps: list[tuple[str, bool]] = []
    written = 0
    for idx, item in enumerate(items):
        row = first_data_row + idx
        col_off = 0
        row_height = DEFAULT_ROW_HEIGHT
        for image in _itemImages(item):
            if written >= IMAGE_MAX_COUNT:
                break
            try:
                path, is_temp = materializeStorageFile(image.file)
            except Exception:
                logger.exception("materialize ordersheet image failed item=%s", item.id)
                continue
            temps.append((path, is_temp))
            try:
                img = XLImage(path)
                img.width, img.height = _scaleEmbedSize(img.width, img.height)
                _addImageWithOffset(ws, img, row, col_off)
                col_off += int(img.width) + 4
                row_height = max(row_height, int(img.height * 0.75))
                written += 1
            except Exception:
                logger.exception("embed ordersheet image failed item=%s", item.id)
        ws.row_dimensions[row].height = row_height
    return temps


def _headerCustomer(ordersheet: Ordersheet) -> str:
    if (ordersheet.customer_display or "").strip():
        return ordersheet.customer_display
    order = getattr(ordersheet, "order", None)
    return defaultCustomerName(order) if order is not None else ""


def _headerEndCustomer(ordersheet: Ordersheet) -> str:
    if (ordersheet.end_customer_display or "").strip():
        return ordersheet.end_customer_display
    order = getattr(ordersheet, "order", None)
    return defaultEndCustomerName(order) if order is not None else ""


def _headerOrderDate(ordersheet: Ordersheet):
    if ordersheet.order_date:
        return ordersheet.order_date
    order = getattr(ordersheet, "order", None)
    if order and getattr(order, "created_at", None):
        return timezone.localtime(order.created_at).date()
    return timezone.localdate()


def _headerExportDate(ordersheet: Ordersheet):
    if ordersheet.export_date:
        return ordersheet.export_date
    order = getattr(ordersheet, "order", None)
    return getattr(order, "delivery_date", None) if order is not None else None


def renderOrdersheetWorkbook(ordersheet: Ordersheet) -> tuple[str, bytes]:
    wb = _loadTemplate()
    ws = wb.active
    items = list(
        ordersheet.items.select_related("image").prefetch_related("extra_images__image").all()
    )
    item_count = max(len(items), 1)

    last_data, sum_row, design_label = _ensureItemRows(ws, item_count)
    design_content = design_label + 1

    order = ordersheet.order if ordersheet.order_id else None
    _set(ws, "A2", _headerCustomer(ordersheet))
    _set(ws, "C2", _headerEndCustomer(ordersheet))
    _set(ws, "D2", order.order_no if order is not None else "")
    order_date = _headerOrderDate(ordersheet)
    _set(ws, "F2", order_date)
    ws["F2"].number_format = "yyyy-mm-dd"
    export_date = _headerExportDate(ordersheet)
    if export_date:
        _set(ws, "G2", export_date)
        ws["G2"].number_format = "yyyy-mm-dd"
    else:
        _set(ws, "G2", None)
    _set(ws, "H2", ordersheet.export_method or "")
    _set(ws, "I2", ordersheet.note or "")

    for idx in range(item_count):
        row = FIRST_DATA_ROW + idx
        item = items[idx] if idx < len(items) else None
        _set(ws, f"A{row}", idx + 1 if item else None)
        if item:
            _set(ws, f"B{row}", item.description or "")
            if item.picture_text:
                _set(ws, f"C{row}", item.picture_text)
            _set(ws, f"D{row}", item.model_no or "")
            _set(ws, f"F{row}", float(item.quantity or 0) or None)
            spare = float(item.spare_quantity or 0)
            _set(ws, f"G{row}", spare if spare else None)
            _set(ws, f"H{row}", item.note_link or "")
            _set(ws, f"I{row}", item.hs_code or "")
        else:
            for col in ("B", "C", "D", "F", "G", "H", "I"):
                _set(ws, f"{col}{row}", None)
        _merge(ws, f"D{row}:E{row}")
        ws.row_dimensions[row].height = DEFAULT_ROW_HEIGHT

    _set(ws, f"G{sum_row}", f"=SUM(F{FIRST_DATA_ROW}:G{last_data})")
    if not (ws[f"A{design_label}"].value or "").strip():
        _set(ws, f"A{design_label}", "Design Issue")
    design_text = ordersheet.design_issue or ""
    _set(ws, f"A{design_content}", design_text)
    _fitDesignIssueRow(ws, design_content, design_text)

    try:
        ws.print_area = None
    except Exception:
        pass
    ws.print_area = f"A1:I{design_content}"

    temps = _writeItemImages(ws, items, FIRST_DATA_ROW)
    buf = BytesIO()
    try:
        wb.save(buf)
    finally:
        for path, is_temp in temps:
            cleanupTempPath(path, is_temp)
    return buildDocumentFilename(ordersheet), buf.getvalue()


def deleteGeneratedDocuments(ordersheet: Ordersheet) -> None:
    """Remove files generated from this document; must run inside a transaction."""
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


def _setGenerationStatus(ordersheet: Ordersheet, status: str, error: str = "") -> None:
    """Update by query so a document deleted meanwhile is ignored instead of raising."""
    Ordersheet.objects.filter(pk=ordersheet.pk).update(
        generation_status=status, generation_error=error, updated_at=timezone.now()
    )


def generateAndAttachOrdersheetDocument(
    ordersheet_id: int, user_id: int | None
) -> list[int]:
    from django.contrib.auth import get_user_model

    User = get_user_model()
    ordersheet = (
        Ordersheet.objects.select_related("order", "order__customer", "order__end_customer")
        .prefetch_related("items", "items__image", "items__extra_images__image")
        .filter(pk=ordersheet_id)
        .first()
    )
    if ordersheet is None:
        logger.warning("generate ordersheet skip: %s missing", ordersheet_id)
        return []

    _setGenerationStatus(ordersheet, Ordersheet.GenerationStatus.PROCESSING)

    user = None
    if user_id:
        user = User.objects.filter(pk=user_id).first()
    if user is None:
        user = ordersheet.created_by
    if user is None:
        user = User.objects.filter(role="admin").order_by("id").first()
    if user is None:
        _setGenerationStatus(ordersheet, Ordersheet.GenerationStatus.FAILED, "无可用上传用户")
        return []

    try:
        filename, content = renderOrdersheetWorkbook(ordersheet)
        attachment_ids = []
        with transaction.atomic():
            # 与删除接口抢同一把行锁：渲染期间单据已被删除就不再留下文件
            if not Ordersheet.objects.select_for_update().filter(pk=ordersheet.pk).first():
                logger.warning("generate ordersheet skip: %s deleted while rendering", ordersheet_id)
                return []
            deleteGeneratedDocuments(ordersheet)
            marked = filename.replace(".xlsx", f" [ordersheet:{ordersheet.id}].xlsx")
            att = StageAttachment(
                order=ordersheet.order,
                stage=Order.Stage.ORDER,
                original_name=marked,
                file_size=len(content) if content is not None else None,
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

        _setGenerationStatus(ordersheet, Ordersheet.GenerationStatus.DONE)
        return attachment_ids
    except Exception as exc:
        logger.exception("generate ordersheet document failed id=%s", ordersheet_id)
        _setGenerationStatus(ordersheet, Ordersheet.GenerationStatus.FAILED, str(exc)[:480])
        return []
