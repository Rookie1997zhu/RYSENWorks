"""Fill BOM xlsx from Bom data and attach to purchase stage."""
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
from apps.common.oss_storage import cleanupTempPath, materializeStorageFile, scheduleStorageDeletesAfterCommit
from apps.orders.models import Order, StageAttachment
from apps.orders.tasks import enqueue_attachment_pdf_conversion

logger = logging.getLogger(__name__)

TEMPLATE_DIR = Path(__file__).resolve().parent / "templates" / "xlsx"
BOM_TEMPLATE = "bom_template.xlsx"

# The template ships two prototype rows carrying the original workbook's
# styling: row 5 is a section header, row 6 a plain item.
FIRST_DATA_ROW = 5
GROUP_PROTO_ROW = 5
ITEM_PROTO_ROW = 6
PROTO_ROW_COUNT = 2

# Template summary block anchors, before rows are inserted or removed.
SUMMARY_MC_ROW = 8
SUMMARY_SALE_ROW = 10
SUMMARY_BENEFIT_ROW = 11
SUMMARY_QTY_ROW = 12
SUMMARY_MARGIN_ROW = 13
SUMMARY_TOTAL_ROW = 14

LAST_COL = 14

IMAGE_COL_WIDTH_PX = 110
IMAGE_MAX_HEIGHT_PX = 140
IMAGE_MAX_COUNT = 200
DEFAULT_ROW_HEIGHT = 18
DATA_ROW_MIN_HEIGHT = 36
GROUP_ROW_HEIGHT = 25.75
GROUP_FILL = PatternFill("solid", fgColor="FF000000")
GROUP_FONT = Font(name="나눔스퀘어_ac", size=16, bold=True, color="FFFFFFFF")
GROUP_BORDER = Border(
    left=Side(style="thin"),
    right=Side(style="thin"),
    top=Side(style="thin"),
    bottom=Side(style="thin"),
)
HEADER_GREEN = PatternFill("solid", fgColor="FF92D050")
DATE_COL_MIN_WIDTH = 12.0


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
    # Guard against stale templates that still point past deleted sheets.
    try:
        if wb.views:
            wb.views[0].firstSheet = 0
            wb.views[0].activeTab = 0
    except Exception:
        pass
    return wb


def _set(ws, coord, value):
    cell = ws[coord]
    if type(cell).__name__ == "MergedCell":
        return
    cell.value = value


def _readPrototypes(ws) -> dict[str, list]:
    """Snapshot the two prototype rows before their cells get reused."""
    return {
        BomItem.RowType.GROUP: [
            copy(ws.cell(GROUP_PROTO_ROW, col)._style)
            for col in range(1, LAST_COL + 1)
        ],
        BomItem.RowType.ITEM: [
            copy(ws.cell(ITEM_PROTO_ROW, col)._style)
            for col in range(1, LAST_COL + 1)
        ],
    }


def _resizeItemBlock(ws, item_count: int) -> int:
    """Grow or shrink the prototype block to hold exactly item_count rows."""
    delta = item_count - PROTO_ROW_COUNT
    if delta > 0:
        ws.insert_rows(FIRST_DATA_ROW + PROTO_ROW_COUNT, amount=delta)
    elif delta < 0:
        ws.delete_rows(FIRST_DATA_ROW + item_count, -delta)
    return FIRST_DATA_ROW + max(item_count, 1) - 1


def _fixHeaderBand(ws):
    """Pin RGB green on every header cell; keep H3/I3 unmerged so neither half goes white."""
    from openpyxl.utils.cell import range_boundaries

    header_merges = [
        str(r) for r in ws.merged_cells.ranges
        if range_boundaries(str(r))[1] >= 3 and range_boundaries(str(r))[3] <= 4
    ]
    for ref in header_merges:
        ws.unmerge_cells(ref)
    for row in (3, 4):
        for col in range(1, LAST_COL + 1):
            cell = ws.cell(row, col)
            cell.fill = HEADER_GREEN
            cell.alignment = Alignment(
                horizontal="center",
                vertical="center",
                wrap_text=bool(cell.alignment.wrap_text) if cell.alignment else False,
            )
            cell.border = GROUP_BORDER
    # Remerge vertical headers, but leave H3:I3 as two green cells (China | blank).
    for ref in header_merges:
        if ref.upper() == "H3:I3":
            continue
        ws.merge_cells(ref)
    if not ws["I3"].value:
        ws["I3"].value = None
    ws["H3"].value = ws["H3"].value or "China"


def _paintGroupRow(ws, row: int):
    """Solid RGB black band across A–N. Skip B:D merge — partners lose fill in xlsx."""
    for col in range(1, LAST_COL + 1):
        cell = ws.cell(row, col)
        if col > 2:
            cell.value = None
        cell.fill = GROUP_FILL
        cell.font = GROUP_FONT
        cell.border = GROUP_BORDER
        horizontal = "left" if col == 2 else "center"
        cell.alignment = Alignment(horizontal=horizontal, vertical="center")
    ws.row_dimensions[row].height = GROUP_ROW_HEIGHT


def _applyRowPrototype(ws, row: int, row_type: str, prototypes: dict[str, list]):
    styles = prototypes[row_type]
    for col in range(1, LAST_COL + 1):
        ws.cell(row, col)._style = copy(styles[col - 1])
    if row_type == BomItem.RowType.GROUP:
        _paintGroupRow(ws, row)


def _summaryRow(base_row: int, item_count: int) -> int:
    return base_row + item_count - PROTO_ROW_COUNT


def _itemImageField(item: BomItem):
    if item.image_id and item.image and item.image.file:
        return item.image.file
    if item.stock_item_id and item.stock_item and item.stock_item.image:
        return item.stock_item.image
    return None


def _writeItemImages(ws, items, first_data_row: int) -> list[tuple[str, bool]]:
    temps: list[tuple[str, bool]] = []
    written = 0
    for idx, item in enumerate(items):
        if item.row_type == BomItem.RowType.GROUP:
            continue
        if written >= IMAGE_MAX_COUNT:
            logger.warning("BOM image limit %s reached, skipping remaining", IMAGE_MAX_COUNT)
            break
        file_field = _itemImageField(item)
        if not file_field:
            continue
        try:
            path, is_temp = materializeStorageFile(file_field)
        except Exception:
            logger.exception("materialize bom image failed item=%s", item.id)
            continue
        temps.append((path, is_temp))
        try:
            img = XLImage(path)
            w, h = float(img.width or 1), float(img.height or 1)
            scale = IMAGE_COL_WIDTH_PX / w
            disp_w = IMAGE_COL_WIDTH_PX
            disp_h = h * scale
            if disp_h > IMAGE_MAX_HEIGHT_PX:
                scale2 = IMAGE_MAX_HEIGHT_PX / disp_h
                disp_w = disp_w * scale2
                disp_h = IMAGE_MAX_HEIGHT_PX
            img.width = int(disp_w)
            img.height = int(disp_h)
            row = first_data_row + idx
            ws.add_image(img, f"C{row}")
            row_h = max(DEFAULT_ROW_HEIGHT, disp_h * 0.75 + 4)
            current = ws.row_dimensions[row].height or DEFAULT_ROW_HEIGHT
            ws.row_dimensions[row].height = max(current, row_h)
            written += 1
        except Exception:
            logger.exception("embed bom image failed item=%s", item.id)
    return temps


def renderBomWorkbook(bom: Bom) -> tuple[str, bytes]:
    wb = _loadTemplate()
    ws = wb.active
    items = list(bom.items.select_related("image", "stock_item").all())
    item_count = max(len(items), 1)

    _fixHeaderBand(ws)
    _set(ws, "A1", bom.title or f"{bom.order.order_no} Part List")
    _set(ws, "J2", bom.version or "V 1.0P")
    # Plain string avoids ###### when the template date format/font is missing.
    doc_date = bom.doc_date or timezone.localdate()
    _set(ws, "K2", doc_date.strftime("%Y-%m-%d") if hasattr(doc_date, "strftime") else str(doc_date))
    ws["K2"].number_format = "General"
    if (ws.column_dimensions["K"].width or 0) < DATE_COL_MIN_WIDTH:
        ws.column_dimensions["K"].width = DATE_COL_MIN_WIDTH
    _set(ws, "M2", bom.author or "")

    prototypes = _readPrototypes(ws)
    last_data = _resizeItemBlock(ws, item_count)

    for idx, item in enumerate(items):
        row = FIRST_DATA_ROW + idx
        _applyRowPrototype(ws, row, item.row_type, prototypes)
        _set(ws, f"A{row}", item.seq_no or "")
        _set(ws, f"B{row}", item.part_name or "")
        if item.row_type == BomItem.RowType.GROUP:
            continue
        _set(ws, f"D{row}", item.description or "")
        _set(ws, f"E{row}", item.material_note or "")
        _set(ws, f"F{row}", item.ref_no or "")
        _set(ws, f"G{row}", float(item.quantity or 0))
        _set(ws, f"H{row}", float(item.unit_price or 0))
        _set(ws, f"I{row}", f"=G{row}*H{row}")
        _set(ws, f"J{row}", item.content_note or "")
        _set(ws, f"K{row}", item.vendor_name or "")
        _set(ws, f"L{row}", item.vendor_contact or "")
        _set(ws, f"M{row}", item.vendor_phone or "")
        _set(ws, f"N{row}", item.remark or "")
        ws.row_dimensions[row].height = max(
            ws.row_dimensions[row].height or DEFAULT_ROW_HEIGHT, DATA_ROW_MIN_HEIGHT
        )

    mc_row = _summaryRow(SUMMARY_MC_ROW, item_count)
    sale_row = _summaryRow(SUMMARY_SALE_ROW, item_count)
    benefit_row = _summaryRow(SUMMARY_BENEFIT_ROW, item_count)
    qty_row = _summaryRow(SUMMARY_QTY_ROW, item_count)
    margin_row = _summaryRow(SUMMARY_MARGIN_ROW, item_count)
    total_row = _summaryRow(SUMMARY_TOTAL_ROW, item_count)

    end = last_data
    rate = float(bom.exchange_rate) if bom.exchange_rate is not None else 0
    _set(ws, f"H{mc_row}", "mc")
    _set(ws, f"I{mc_row}", f"=SUM(I{FIRST_DATA_ROW}:I{end})")

    sale = float(bom.sale_price) if bom.sale_price is not None else 0
    _set(ws, f"H{sale_row}", "Sale Price")
    _set(ws, f"I{sale_row}", sale)
    _set(ws, f"J{sale_row}", "▶ K Price")
    _set(ws, f"K{sale_row}", f"=I{sale_row}*{rate}" if rate else "")

    _set(ws, f"H{benefit_row}", "Unit benefit")
    _set(ws, f"I{benefit_row}", f"=I{sale_row}-I{mc_row}")
    _set(ws, f"J{benefit_row}", "▶ K Price")
    _set(ws, f"K{benefit_row}", f"=I{benefit_row}*{rate}" if rate else "")

    qty = bom.plan_quantity or 0
    _set(ws, f"H{qty_row}", "Q'ty")
    _set(ws, f"I{qty_row}", qty)
    _set(ws, f"J{qty_row}", "Exchange")
    _set(ws, f"K{qty_row}", rate)

    _set(ws, f"J{margin_row}", "Magin Rate")
    _set(ws, f"K{margin_row}", f"=IF(I{sale_row}=0,\"\",I{benefit_row}/I{sale_row})")

    _set(ws, f"H{total_row}", "Total Benefit")
    _set(ws, f"I{total_row}", f"=I{benefit_row}*I{qty_row}")
    _set(ws, f"J{total_row}", "▶ K Price")
    _set(ws, f"K{total_row}", f"=I{total_row}*{rate}" if rate else "")

    temps = _writeItemImages(ws, items, FIRST_DATA_ROW)
    buf = BytesIO()
    try:
        wb.save(buf)
    finally:
        for path, is_temp in temps:
            cleanupTempPath(path, is_temp)

    return buildDocumentFilename(bom), buf.getvalue()


def _deletePreviousGenerated(bom: Bom):
    marker = f"[bom:{bom.id}]"
    qs = StageAttachment.objects.filter(
        order_id=bom.order_id,
        stage=Order.Stage.PURCHASE,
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
            _deletePreviousGenerated(bom)
            marked = filename.replace(".xlsx", f" [bom:{bom.id}].xlsx")
            att = StageAttachment(
                order=bom.order,
                stage=Order.Stage.PURCHASE,
                original_name=marked,
                is_image=False,
                display_zone=StageAttachment.DisplayZone.PANEL,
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
