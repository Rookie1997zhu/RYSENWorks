"""Fill BOM xlsx (new HM layout) from Bom data and attach to purchase stage."""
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
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from apps.boms.models import Bom, BomItem
from apps.common.oss_storage import cleanupTempPath, materializeStorageFile
from apps.orders.models import Order, StageAttachment
from apps.orders.tasks import enqueue_attachment_pdf_conversion

logger = logging.getLogger(__name__)

TEMPLATE_DIR = Path(__file__).resolve().parent / "templates" / "xlsx"
BOM_TEMPLATE = "bom_template.xlsx"

FIRST_DATA_ROW = 4
LAST_COL = 19

IMAGE_COL_WIDTH_PX = 160
IMAGE_MAX_HEIGHT_PX = 90
IMAGE_MAX_COUNT = 200
DEFAULT_ROW_HEIGHT = 60
GROUP_ROW_HEIGHT = 22
PRODUCT_FILL = PatternFill("solid", fgColor="FFDDEBF7")
GROUP_FILL = PatternFill("solid", fgColor="FFF2F2F2")
THIN = Border(
    left=Side(style="thin"),
    right=Side(style="thin"),
    top=Side(style="thin"),
    bottom=Side(style="thin"),
)


def _safeName(text: str, max_len: int = 40) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]+', " ", (text or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:max_len] or "BOM"


def buildDocumentFilename(bom: Bom) -> str:
    d = bom.doc_date or timezone.localdate()
    date_part = d.strftime("%Y%m%d")
    version = _safeName(bom.version or "V1", 16)
    order_no = _safeName(bom.order.order_no if bom.order_id else "ORDER", 20)
    return f"{order_no} BOM {version} {date_part}.xlsx"


def _loadTemplate():
    import openpyxl

    path = TEMPLATE_DIR / BOM_TEMPLATE
    if not path.is_file():
        raise FileNotFoundError(f"Template missing: {path}")
    wb = openpyxl.load_workbook(path)
    try:
        if wb.views:
            wb.views[0].firstSheet = 0
            wb.views[0].activeTab = 0
    except Exception:
        pass
    for ws in wb.worksheets:
        ws._images = []
        if hasattr(ws, "_drawing"):
            ws._drawing = None
    return wb


def _set(ws, coord, value):
    cell = ws[coord]
    if type(cell).__name__ == "MergedCell":
        return
    cell.value = value


def _copyRowStyle(ws, src_row: int, dest_row: int):
    for col in range(1, LAST_COL + 1):
        src = ws.cell(src_row, col)
        dest = ws.cell(dest_row, col)
        if src.has_style:
            dest._style = copy(src._style)
        dest.number_format = src.number_format


def _resizeRows(ws, row_count: int) -> int:
    count = max(row_count, 1)
    # Template has one prototype at FIRST_DATA_ROW
    extra = count - 1
    if extra > 0:
        ws.insert_rows(FIRST_DATA_ROW + 1, amount=extra)
        for offset in range(1, count):
            dest = FIRST_DATA_ROW + offset
            _copyRowStyle(ws, FIRST_DATA_ROW, dest)
    return FIRST_DATA_ROW + count - 1


def _levelCols(level: int) -> tuple:
    if level <= 1:
        return (3, 1)
    if level == 2:
        return (4, 2)
    return (5, 3)


def _isSelfFormula(formula: str) -> bool:
    text = (formula or "").strip()
    if not text.startswith("="):
        return False
    # References other cells like M13 / O8 — treat as cross-row
    return not re.search(r"[A-Z]+\d+", text, re.I)


def _itemImageField(item: BomItem):
    if item.image_id and item.image and item.image.file:
        return item.image.file
    if item.stock_item_id and item.stock_item and item.stock_item.image:
        return item.stock_item.image
    return None


def _writeItemImages(ws, rows: list, first_data_row: int) -> list[tuple[str, bool]]:
    temps: list[tuple[str, bool]] = []
    written = 0
    for idx, item in enumerate(rows):
        if item is None:
            continue
        if written >= IMAGE_MAX_COUNT:
            break
        file_field = _itemImageField(item) if hasattr(item, "image_id") else None
        if not file_field:
            continue
        try:
            path, is_temp = materializeStorageFile(file_field)
        except Exception:
            logger.exception("materialize bom image failed item=%s", getattr(item, "id", None))
            continue
        temps.append((path, is_temp))
        try:
            img = XLImage(path)
            w, h = float(img.width or 1), float(img.height or 1)
            scale = min(IMAGE_COL_WIDTH_PX / w, IMAGE_MAX_HEIGHT_PX / h)
            img.width = int(w * scale)
            img.height = int(h * scale)
            row = first_data_row + idx
            ws.add_image(img, f"H{row}")
            ws.row_dimensions[row].height = DEFAULT_ROW_HEIGHT
            written += 1
        except Exception:
            logger.exception("embed bom image failed")
    return temps


def _buildExportRows(items: list[BomItem]) -> list:
    """Flatten items and insert a total row after each product segment."""
    rows: list = []
    buffer: list = []
    current_product = None

    def flush():
        nonlocal buffer, current_product
        if current_product is not None:
            rows.append(current_product)
            rows.extend(buffer)
            rows.append({"kind": "total"})
            buffer = []
            current_product = None

    for item in items:
        if item.row_type == BomItem.RowType.PRODUCT:
            flush()
            current_product = item
        else:
            buffer.append(item)
    if current_product is not None:
        flush()
    elif buffer:
        rows.extend(buffer)
        rows.append({"kind": "total"})
    return rows


def renderBomWorkbook(bom: Bom) -> tuple[str, bytes]:
    wb = _loadTemplate()
    ws = wb.active
    items = list(bom.items.select_related("image", "stock_item").all())
    export_rows = _buildExportRows(items)
    row_count = max(len(export_rows), 1)
    last_data = _resizeRows(ws, row_count)

    _set(ws, "A1", bom.title or f"{bom.order.order_no} Part List")
    _set(ws, "I2", bom.version or "V 1.0P")
    doc_date = bom.doc_date or timezone.localdate()
    _set(ws, "J2", doc_date.strftime("%Y-%m-%d"))
    _set(ws, "L2", bom.author or "")

    image_items = []
    segment_start = None
    for idx in range(row_count):
        row = FIRST_DATA_ROW + idx
        entry = export_rows[idx] if idx < len(export_rows) else None
        for col in range(1, LAST_COL + 1):
            cell = ws.cell(row, col)
            if type(cell).__name__ != "MergedCell":
                cell.value = None

        if isinstance(entry, dict) and entry.get("kind") == "total":
            _set(ws, f"N{row}", "合计：")
            if segment_start is None:
                segment_start = row
            _set(ws, f"O{row}", f"=SUM(O{segment_start}:O{row - 1})")
            image_items.append(None)
            segment_start = None
            continue

        item = entry
        image_items.append(item)
        if item is None:
            continue

        if item.row_type == BomItem.RowType.PRODUCT:
            segment_start = row + 1
            _set(ws, f"F{row}", item.part_name or "")
            _set(ws, f"M{row}", float(item.quantity or 0) or None)
            for col in range(1, LAST_COL + 1):
                ws.cell(row, col).fill = PRODUCT_FILL
            ws.row_dimensions[row].height = DEFAULT_ROW_HEIGHT
            continue

        if item.row_type == BomItem.RowType.GROUP:
            _set(ws, f"A{row}", item.group_label or item.part_name or "")
            _set(ws, f"G{row}", item.description or item.part_name or "")
            level = item.level or 1
            col, _ = _levelCols(level)
            _set(ws, f"{chr(64 + col)}{row}", level)
            for c in range(1, LAST_COL + 1):
                ws.cell(row, c).fill = GROUP_FILL
            ws.row_dimensions[row].height = GROUP_ROW_HEIGHT
            if segment_start is None:
                segment_start = row
            continue

        if segment_start is None:
            segment_start = row
        _set(ws, f"A{row}", item.group_label or "")
        _set(ws, f"B{row}", item.seq_no or "")
        level = item.level or 0
        if level:
            col, val = _levelCols(level)
            _set(ws, f"{chr(64 + col)}{row}", val if level <= 3 else level)
        _set(ws, f"F{row}", item.part_name or "")
        _set(ws, f"G{row}", item.description or "")
        _set(ws, f"I{row}", item.ref_no or "")
        _set(ws, f"J{row}", item.type1 or "")
        _set(ws, f"K{row}", item.type_note or item.content_note or "")
        _set(ws, f"L{row}", item.official_vendor or "")
        if item.quantity_formula and _isSelfFormula(item.quantity_formula):
            _set(ws, f"M{row}", item.quantity_formula)
        else:
            _set(ws, f"M{row}", float(item.quantity or 0))
        if item.unit_price_formula and _isSelfFormula(item.unit_price_formula):
            _set(ws, f"N{row}", item.unit_price_formula)
        else:
            _set(ws, f"N{row}", float(item.unit_price or 0))
        _set(ws, f"O{row}", f"=M{row}*N{row}")
        _set(ws, f"P{row}", item.vendor_name or "")
        _set(ws, f"Q{row}", item.vendor_contact or "")
        _set(ws, f"R{row}", item.vendor_phone or "")
        _set(ws, f"S{row}", item.remark or "")
        ws.row_dimensions[row].height = DEFAULT_ROW_HEIGHT

    try:
        ws.print_area = None
    except Exception:
        pass
    ws.print_area = f"A3:O{last_data}"

    temps = _writeItemImages(ws, image_items, FIRST_DATA_ROW)
    buf = BytesIO()
    try:
        wb.save(buf)
    finally:
        for path, is_temp in temps:
            cleanupTempPath(path, is_temp)
    return buildDocumentFilename(bom), buf.getvalue()


def generateAndAttachBomDocument(bom_id: int, user_id: int | None) -> list[int]:
    from django.contrib.auth import get_user_model

    User = get_user_model()
    bom = (
        Bom.objects.select_related("order")
        .prefetch_related("items", "items__image", "items__stock_item")
        .filter(pk=bom_id)
        .first()
    )
    if bom is None:
        logger.warning("generate bom skip: bom %s missing", bom_id)
        return []

    bom.generation_status = Bom.GenerationStatus.PROCESSING
    bom.generation_error = ""
    bom.save(update_fields=["generation_status", "generation_error", "updated_at"])

    user = None
    if user_id:
        user = User.objects.filter(pk=user_id).first()
    if user is None:
        user = bom.created_by
    if user is None:
        user = User.objects.filter(role="admin").order_by("id").first()
    if user is None:
        bom.generation_status = Bom.GenerationStatus.FAILED
        bom.generation_error = "无可用上传用户"
        bom.save(update_fields=["generation_status", "generation_error", "updated_at"])
        return []

    try:
        filename, content = renderBomWorkbook(bom)
        attachment_ids = []
        with transaction.atomic():
            stamp = timezone.localtime().strftime("%H%M%S")
            marked = filename.replace(".xlsx", f" [bom:{bom.id}] {stamp}.xlsx")
            att = StageAttachment(
                order=bom.order,
                stage=Order.Stage.PURCHASE,
                original_name=marked,
                file_size=len(content) if content is not None else None,
                is_image=False,
                display_zone=StageAttachment.DisplayZone.BOM,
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

        bom.generation_status = Bom.GenerationStatus.DONE
        bom.generation_error = ""
        bom.save(update_fields=["generation_status", "generation_error", "updated_at"])
        return attachment_ids
    except Exception as exc:
        logger.exception("generate bom document failed bom=%s", bom_id)
        bom.generation_status = Bom.GenerationStatus.FAILED
        bom.generation_error = str(exc)[:480]
        bom.save(update_fields=["generation_status", "generation_error", "updated_at"])
        return []
