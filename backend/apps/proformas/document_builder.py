"""Fill Proforma Invoice xlsx (HM-26-235 layout) and attach to order stage."""
from __future__ import annotations

import logging
import re
from copy import copy
from datetime import date
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone
from openpyxl.drawing.image import Image as XLImage

from apps.common.oss_storage import cleanupTempPath, materializeStorageFile, scheduleStorageDeletesAfterCommit
from apps.orders.models import Order, StageAttachment
from apps.orders.tasks import enqueue_attachment_pdf_conversion
from apps.proformas.models import ProformaInvoice
from apps.proformas.serializers import formatTelFax

logger = logging.getLogger(__name__)

TEMPLATE_DIR = Path(__file__).resolve().parent / "templates" / "xlsx"
PI_TEMPLATE = "proforma_invoice.xlsx"

FIRST_DATA_ROW = 17
TOTAL_ROW_TEMPLATE = 19
PAYMENT_ROW_TEMPLATE = 25
REMARK_ROW_TEMPLATE = 26
SIGN_ROW_TEMPLATE = 28
LAST_COL = 12

IMAGE_COL_WIDTH_PX = 200
IMAGE_MAX_HEIGHT_PX = 120
IMAGE_MAX_COUNT = 100
DEFAULT_ROW_HEIGHT = 90

DEFAULT_OFFER_NOTE = "  We take the pleasure in offering you as follows :"
DEFAULT_PAYMENT_TERMS = (
    "1. Payment Terms : TT in Advance (정식 발주, 50% /선적 전 잔금 50% 입금 )"
)

QTY_FMT = '_-* #,##0_-;\\-* #,##0_-;_-* "-"_-;_-@_-'
PRICE_FMT = '_ [$¥-804]* #,##0.00_ ;_ [$¥-804]* \\-#,##0.00_ ;_ [$¥-804]* "-"??_ ;_ @_ '
PCT_FMT = "0.00%"

_TEXT_NODE_RE = re.compile(r"<t>([^<]*)</t>")


def _restoreWhitespacePreserve(xlsx_bytes: bytes) -> bytes:
    def _fix(match):
        text = match.group(1)
        if text and text != text.strip():
            return f'<t xml:space="preserve">{text}</t>'
        return match.group(0)

    out = BytesIO()
    with ZipFile(BytesIO(xlsx_bytes)) as zin, ZipFile(out, "w", ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename.startswith("xl/worksheets/sheet") or item.filename == "xl/sharedStrings.xml":
                data = _TEXT_NODE_RE.sub(_fix, data.decode("utf-8")).encode("utf-8")
            zout.writestr(item, data)
    return out.getvalue()


def _safeName(text: str, max_len: int = 40) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]+', " ", (text or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:max_len] or "PI"


def buildDocumentFilename(proforma: ProformaInvoice) -> str:
    d = proforma.issue_date or timezone.localdate()
    date_part = d.strftime("%Y%m%d")
    pi_no = _safeName(proforma.pi_no or "PI", 24)
    order_no = _safeName(proforma.order.order_no if proforma.order_id else "ORDER", 20)
    return f"{order_no} {pi_no} {date_part}.xlsx"


def _formatShipOut(d: date | None) -> str:
    if not d:
        return ""
    return f"{d.strftime('%y')}.{d.strftime('%m')}.{d.strftime('%d')}"


def _loadTemplate():
    import openpyxl

    path = TEMPLATE_DIR / PI_TEMPLATE
    if not path.is_file():
        raise FileNotFoundError(f"Template missing: {path}")
    wb = openpyxl.load_workbook(path, rich_text=True)
    try:
        if wb.views:
            wb.views[0].firstSheet = 0
            wb.views[0].activeTab = 0
        wb.calculation.fullCalcOnLoad = True
    except Exception:
        pass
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
        from openpyxl.utils.cell import coordinate_to_tuple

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


def _ensureItemRows(ws, item_count: int) -> tuple[int, int]:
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
            ws.cell(dest, 7).value = f"=F{dest}*E{dest}"
            ws.cell(dest, 10).value = f"=I{dest}*E{dest}"
            ws.cell(dest, 11).value = f"=(F{dest}-I{dest})*E{dest}"
            ws.cell(dest, 12).value = f"=K{dest}/G{dest}"
    else:
        _merge(ws, f"B{FIRST_DATA_ROW}:C{FIRST_DATA_ROW}")

    last_data = FIRST_DATA_ROW + count - 1
    total_row = last_data + 1
    return last_data, total_row


def _itemImageField(item):
    if getattr(item, "image_id", None) and item.image and item.image.file:
        return item.image.file
    stock = item.stock_item
    if stock and stock.image:
        return stock.image
    return None


def _writeItemImages(ws, items, first_data_row: int) -> list[tuple[str, bool]]:
    temps: list[tuple[str, bool]] = []
    written = 0
    for idx, item in enumerate(items):
        if written >= IMAGE_MAX_COUNT:
            break
        file_field = _itemImageField(item)
        if not file_field:
            continue
        try:
            path, is_temp = materializeStorageFile(file_field)
        except Exception:
            logger.exception("materialize pi image failed item=%s", item.id)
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
            logger.exception("embed pi image failed item=%s", item.id)
    return temps


def renderProformaWorkbook(proforma: ProformaInvoice) -> tuple[str, bytes]:
    wb = _loadTemplate()
    ws = wb.active
    items = list(
        proforma.items.select_related(
            "image", "stock_item", "stock_item__product"
        ).all()
    )
    item_count = max(len(items), 1)
    last_data, total_row = _ensureItemRows(ws, item_count)
    shift = total_row - TOTAL_ROW_TEMPLATE
    payment_row = PAYMENT_ROW_TEMPLATE + shift
    remark_row = REMARK_ROW_TEMPLATE + shift
    sign_row = SIGN_ROW_TEMPLATE + shift

    order = proforma.order if proforma.order_id else None

    _set(ws, "C8", proforma.pi_no or "")
    if proforma.issue_date:
        _set(ws, "C9", proforma.issue_date)
        ws["C9"].number_format = "[$-409]d/mmm/yyyy;@"
    else:
        _set(ws, "C9", None)

    customer_name = proforma.customer_name or ""
    if proforma.customer_contact:
        customer_name = f"{customer_name} / (ATTN,TO) {proforma.customer_contact}".strip(" /")
    _set(ws, "C10", customer_name)
    _set(ws, "C11", formatTelFax(proforma.customer_phone, proforma.customer_fax))
    _set(ws, "C12", proforma.customer_address or "")

    _set(ws, "F8", order.order_no if order is not None else "")
    _set(
        ws,
        "F9",
        _formatShipOut(getattr(order, "delivery_date", None) if order is not None else None),
    )
    _set(ws, "F10", proforma.side_schedule_note or "")
    _set(ws, "F11", proforma.side_owner_note or "")
    _set(ws, "F12", proforma.side_payment_note or "")
    _set(ws, "H9", proforma.side_shipping_note or "")

    offer = (proforma.offer_note or "").strip() or DEFAULT_OFFER_NOTE
    _set(ws, "A14", offer if offer.startswith(" ") else f" {offer}")

    if proforma.exchange_rate is not None:
        _set(ws, "H14", float(proforma.exchange_rate))

    for idx in range(item_count):
        row = FIRST_DATA_ROW + idx
        item = items[idx] if idx < len(items) else None
        if item:
            display_no = (item.source_line_no or "").strip() or str(idx + 1)
            _set(ws, f"A{row}", display_no)
            _set(ws, f"B{row}", item.model_name or "")
            if item.picture_text:
                _set(ws, f"D{row}", item.picture_text)
            _set(ws, f"E{row}", float(item.quantity or 0))
            _set(ws, f"F{row}", float(item.unit_price or 0))
            _set(ws, f"H{row}", item.remark or "")
            _set(ws, f"I{row}", float(item.real_price or 0))
        else:
            _set(ws, f"A{row}", None)
            for col in ("B", "E", "F", "H", "I"):
                _set(ws, f"{col}{row}", None)
        ws[f"G{row}"].value = f"=F{row}*E{row}"
        ws[f"J{row}"].value = f"=I{row}*E{row}"
        ws[f"K{row}"].value = f"=(F{row}-I{row})*E{row}"
        ws[f"L{row}"].value = f"=K{row}/G{row}"
        ws[f"E{row}"].number_format = QTY_FMT
        ws[f"F{row}"].number_format = PRICE_FMT
        ws[f"I{row}"].number_format = PRICE_FMT
        _merge(ws, f"B{row}:C{row}")
        ws.row_dimensions[row].height = DEFAULT_ROW_HEIGHT

    end = last_data
    _set(ws, f"A{total_row}", "Total(￥)")
    _merge(ws, f"A{total_row}:C{total_row}")
    _set(ws, f"E{total_row}", f"=SUM(E{FIRST_DATA_ROW}:E{end})")
    _set(ws, f"G{total_row}", f"=SUM(G{FIRST_DATA_ROW}:G{end})")
    _set(ws, f"H{total_row}", f"=G{total_row}*H14")
    _set(ws, f"J{total_row}", f"=SUM(J{FIRST_DATA_ROW}:J{end})")
    _set(ws, f"K{total_row}", f"=SUM(K{FIRST_DATA_ROW}:K{end})")
    _set(ws, f"L{total_row}", f"=K{total_row}/G{total_row}")

    order_amount_row = total_row + 1
    freight_row = total_row + 2
    margin_row = total_row + 3
    profit_row = total_row + 4
    if proforma.order_amount_krw is not None:
        _set(ws, f"H{order_amount_row}", float(proforma.order_amount_krw))
    _set(ws, f"G{freight_row}", proforma.freight_note or "")
    if proforma.freight_amount is not None:
        _set(ws, f"H{freight_row}", float(proforma.freight_amount))
    _set(ws, f"H{margin_row}", f"=H{order_amount_row}/(H{total_row}+H{freight_row})-1")
    _set(ws, f"H{profit_row}", f"=H{order_amount_row}-H{total_row}-H{freight_row}")

    payment = (proforma.payment_terms or "").strip() or DEFAULT_PAYMENT_TERMS
    _set(ws, f"A{payment_row}", payment)
    remark = (proforma.remark or "").strip()
    _set(ws, f"A{remark_row}", f"2. Remark : {remark}".rstrip())
    _set(ws, f"A{sign_row}", proforma.customer_name or "")

    last_print_row = max(sign_row + 5, total_row + 12)
    try:
        ws.print_area = None
    except Exception:
        pass
    ws.print_area = f"A1:H{last_print_row}"

    temps = _writeItemImages(ws, items, FIRST_DATA_ROW)
    buf = BytesIO()
    try:
        wb.save(buf)
    finally:
        for path, is_temp in temps:
            cleanupTempPath(path, is_temp)
    return buildDocumentFilename(proforma), _restoreWhitespacePreserve(buf.getvalue())


def deleteGeneratedDocuments(proforma: ProformaInvoice) -> None:
    """Remove files generated from this document; must run inside a transaction."""
    marker = f"[proforma:{proforma.id}]"
    qs = StageAttachment.objects.filter(
        order_id=proforma.order_id,
        stage=Order.Stage.ORDER,
        display_zone=StageAttachment.DisplayZone.PROFORMA,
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


def _setGenerationStatus(proforma: ProformaInvoice, status: str, error: str = "") -> None:
    """Update by query so a document deleted meanwhile is ignored instead of raising."""
    ProformaInvoice.objects.filter(pk=proforma.pk).update(
        generation_status=status, generation_error=error, updated_at=timezone.now()
    )


def generateAndAttachProformaDocument(proforma_id: int, user_id: int | None) -> list[int]:
    from django.contrib.auth import get_user_model

    User = get_user_model()
    proforma = (
        ProformaInvoice.objects.select_related("order", "customer")
        .prefetch_related("items", "items__image", "items__stock_item")
        .filter(pk=proforma_id)
        .first()
    )
    if proforma is None:
        logger.warning("generate pi skip: proforma %s missing", proforma_id)
        return []

    _setGenerationStatus(proforma, ProformaInvoice.GenerationStatus.PROCESSING)

    user = None
    if user_id:
        user = User.objects.filter(pk=user_id).first()
    if user is None:
        user = proforma.created_by
    if user is None:
        user = User.objects.filter(role="admin").order_by("id").first()
    if user is None:
        _setGenerationStatus(proforma, ProformaInvoice.GenerationStatus.FAILED, "无可用上传用户")
        return []

    try:
        filename, content = renderProformaWorkbook(proforma)
        attachment_ids = []
        with transaction.atomic():
            # 与删除接口抢同一把行锁：渲染期间单据已被删除就不再留下文件
            if not ProformaInvoice.objects.select_for_update().filter(pk=proforma.pk).first():
                logger.warning("generate proforma skip: %s deleted while rendering", proforma_id)
                return []
            deleteGeneratedDocuments(proforma)
            marked = filename.replace(".xlsx", f" [proforma:{proforma.id}].xlsx")
            att = StageAttachment(
                order=proforma.order,
                stage=Order.Stage.ORDER,
                original_name=marked,
                file_size=len(content) if content is not None else None,
                is_image=False,
                display_zone=StageAttachment.DisplayZone.PROFORMA,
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

        _setGenerationStatus(proforma, ProformaInvoice.GenerationStatus.DONE)
        return attachment_ids
    except Exception as exc:
        logger.exception("generate proforma document failed proforma=%s", proforma_id)
        _setGenerationStatus(proforma, ProformaInvoice.GenerationStatus.FAILED, str(exc)[:480])
        return []
