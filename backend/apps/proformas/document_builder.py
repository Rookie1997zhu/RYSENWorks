"""Fill Proforma Invoice xlsx from ProformaInvoice data and attach to order stage."""
from __future__ import annotations

import logging
import re
from copy import copy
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
TOTAL_ROW_TEMPLATE = 18
# Sample-relative footer offsets from Total row (after 1-row collapse of 5-item sample)
REMARK_OFFSET = 2       # total+2 : free remark band (sample A24)
PAYMENT_OFFSET = 4      # total+4 : payment terms (sample A26)
REMARK_LABEL_OFFSET = 5 # total+5 : "2. Remark：" (sample A27)
SIGN_OFFSET = 7         # total+7 : customer signature (sample A29)
LAST_COL = 15

IMAGE_COL_WIDTH_PX = 110
IMAGE_MAX_HEIGHT_PX = 70
IMAGE_MAX_COUNT = 100
DEFAULT_ROW_HEIGHT = 44.5

DEFAULT_LOGISTICS_NOTE = "국제물류 / 송금방식 확인중…"
DEFAULT_OFFER_NOTE = "We take the pleasure in offering you as follows :"
DEFAULT_PAYMENT_TERMS = (
    "1. Payment Terms : TT in Advance (정식 발주 50% / 출고 전 50%, EX-Work)"
)

QTY_FMT = '_-* #,##0_-;\\-* #,##0_-;_-* "-"_-;_-@_-'
PRICE_FMT = '_ [$¥-804]* #,##0.000_ ;_ [$¥-804]* \\-#,##0.000_ ;_ [$¥-804]* "-"??_ ;_ @_ '
TOTAL_FMT = '_ [$¥-804]* #,##0.0_ ;_ [$¥-804]* \\-#,##0.0_ ;_ [$¥-804]* "-"??_ ;_ @_ '
MONEY2_FMT = '_ [$¥-804]* #,##0.00_ ;_ [$¥-804]* \\-#,##0.00_ ;_ [$¥-804]* "-"??_ ;_ @_ '
TOTAL_SUM_FMT = '_ [$¥-804]* #,##0_ ;_ [$¥-804]* \\-#,##0_ ;_ [$¥-804]* "-"??_ ;_ @_ '
PCT_FMT = "0.000%"

# openpyxl omits xml:space on rich-text runs that have rPr; Excel then strips the newline
# run in A1 (company EN + CN title). Match bare <t> only so already-preserved nodes stay intact.
_TEXT_NODE_RE = re.compile(r"<t>([^<]*)</t>")


def _restoreWhitespacePreserve(xlsx_bytes: bytes) -> bytes:
    """Restore xml:space=\"preserve\" on text nodes that need leading/trailing whitespace."""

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


def buildLogisticsRichText(text: str):
    """Match sample F8: blue 'prefix / ' + red remainder (Nanum Square 24 bold)."""
    from openpyxl.cell.rich_text import CellRichText, TextBlock
    from openpyxl.cell.text import InlineFont
    from openpyxl.styles.colors import Color

    raw = (text or "").strip() or DEFAULT_LOGISTICS_NOTE
    # Prefer sample ellipsis character
    raw = raw.replace("...", "…")
    sep = " / "
    if sep in raw:
        left, right = raw.split(sep, 1)
        left_part = f"{left}{sep}"
        right_part = right
    else:
        left_part = raw
        right_part = ""

    red = InlineFont(
        rFont="나눔스퀘어_ac",
        charset=129,
        family=3,
        b=True,
        sz=24.0,
        color=Color(rgb="FFFF0000"),
    )
    if right_part:
        return CellRichText(left_part, TextBlock(red, right_part))
    return CellRichText(left_part)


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
    # Drop any leftover sample drawings so generated files never inherit ghost images.
    for ws in wb.worksheets:
        ws._images = []
        if hasattr(ws, "_drawing"):
            ws._drawing = None
    return wb


def _cleanCellText(value):
    """Strip Excel-illegal control chars from plain strings."""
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
    """Remove merges that touch rows >= start_row. insert_rows leaves stale merges otherwise."""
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
    """Expand/shrink single prototype data row. Return (last_data_row, total_row)."""
    count = max(item_count, 1)
    extra = count - 1
    if extra > 0:
        # Drop footer/data merges first so insert_rows cannot leave overlapping ghosts.
        _unmergeFromRow(ws, FIRST_DATA_ROW)
        ws.insert_rows(FIRST_DATA_ROW + 1, amount=extra)
        for offset in range(count):
            dest = FIRST_DATA_ROW + offset
            if offset > 0:
                _copyRowStyle(ws, FIRST_DATA_ROW, dest)
                ws.row_dimensions[dest].height = DEFAULT_ROW_HEIGHT
            _merge(ws, f"B{dest}:C{dest}")
            for col, formula in (
                (9, f"=H{dest}*G{dest}"),
                (12, f"=K{dest}*G{dest}"),
                (13, f"=H{dest}-K{dest}"),
                (14, f"=M{dest}*G{dest}"),
                (15, f'=IF(K{dest}=0,"",H{dest}/K{dest}-1)'),
            ):
                ws.cell(dest, col).value = formula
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
            logger.warning("PI image limit %s reached, skipping remaining", IMAGE_MAX_COUNT)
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
            scale = IMAGE_COL_WIDTH_PX / w
            disp_w = IMAGE_COL_WIDTH_PX
            disp_h = h * scale
            if disp_h > IMAGE_MAX_HEIGHT_PX:
                scale2 = IMAGE_MAX_HEIGHT_PX / disp_h
                disp_w *= scale2
                disp_h = IMAGE_MAX_HEIGHT_PX
            img.width = int(disp_w)
            img.height = int(disp_h)
            row = first_data_row + idx
            ws.add_image(img, f"E{row}")
            row_h = max(DEFAULT_ROW_HEIGHT, disp_h * 0.75 + 4)
            current = ws.row_dimensions[row].height or DEFAULT_ROW_HEIGHT
            ws.row_dimensions[row].height = max(current, row_h)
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
    footer_shift = total_row - TOTAL_ROW_TEMPLATE
    remark_row = TOTAL_ROW_TEMPLATE + REMARK_OFFSET + footer_shift
    payment_row = TOTAL_ROW_TEMPLATE + PAYMENT_OFFSET + footer_shift
    remark_label_row = TOTAL_ROW_TEMPLATE + REMARK_LABEL_OFFSET + footer_shift
    sign_row = TOTAL_ROW_TEMPLATE + SIGN_OFFSET + footer_shift

    # Header — only overwrite values; keep template fonts/borders
    _set(ws, "C8", proforma.pi_no or "")
    if proforma.issue_date:
        _set(ws, "C9", proforma.issue_date)
        ws["C9"].number_format = "[$-409]d/mmm/yyyy;@"
    else:
        _set(ws, "C9", None)
    _set(ws, "C10", proforma.customer_name or "")
    _set(ws, "C11", proforma.customer_contact or "")
    _set(ws, "C12", formatTelFax(proforma.customer_phone, proforma.customer_fax))
    _set(ws, "C13", proforma.customer_address or "")

    logistics = (proforma.logistics_note or "").strip() or DEFAULT_LOGISTICS_NOTE
    _set(ws, "F8", buildLogisticsRichText(logistics))

    offer = (proforma.offer_note or "").strip() or DEFAULT_OFFER_NOTE
    _set(ws, "A14", offer)

    # Items — write values onto prototype styles (do not reset fonts)
    for idx in range(item_count):
        row = FIRST_DATA_ROW + idx
        item = items[idx] if idx < len(items) else None
        _set(ws, f"A{row}", idx + 1 if item else None)
        if item:
            _set(ws, f"B{row}", item.model_name or "")
            _set(ws, f"D{row}", item.specification or "")
            _set(ws, f"F{row}", item.end_customer or "")
            _set(ws, f"G{row}", float(item.quantity or 0))
            _set(ws, f"H{row}", float(item.unit_price or 0))
            _set(ws, f"J{row}", item.remark or "")
            _set(ws, f"K{row}", float(item.real_price or 0))
        else:
            for col in ("B", "D", "F", "G", "H", "J", "K"):
                _set(ws, f"{col}{row}", None)
        # Keep number formats from prototype / sample
        if not ws[f"G{row}"].number_format or ws[f"G{row}"].number_format == "General":
            ws[f"G{row}"].number_format = QTY_FMT
        if not ws[f"H{row}"].number_format or ws[f"H{row}"].number_format == "General":
            ws[f"H{row}"].number_format = PRICE_FMT
        ws[f"I{row}"].value = f"=H{row}*G{row}"
        if not ws[f"I{row}"].number_format or ws[f"I{row}"].number_format == "General":
            ws[f"I{row}"].number_format = TOTAL_FMT
        if not ws[f"K{row}"].number_format or ws[f"K{row}"].number_format == "General":
            ws[f"K{row}"].number_format = PRICE_FMT
        ws[f"L{row}"].value = f"=K{row}*G{row}"
        ws[f"L{row}"].number_format = MONEY2_FMT
        ws[f"M{row}"].value = f"=H{row}-K{row}"
        ws[f"M{row}"].number_format = MONEY2_FMT
        ws[f"N{row}"].value = f"=M{row}*G{row}"
        ws[f"N{row}"].number_format = MONEY2_FMT
        ws[f"O{row}"].value = f'=IF(K{row}=0,"",H{row}/K{row}-1)'
        ws[f"O{row}"].number_format = PCT_FMT
        _merge(ws, f"B{row}:C{row}")

    # Totals (sample merge A{total}:F{total})
    _set(ws, f"A{total_row}", "Total(￥)")
    end = last_data
    _set(ws, f"G{total_row}", f"=SUM(G{FIRST_DATA_ROW}:G{end})")
    _set(ws, f"I{total_row}", f"=SUM(I{FIRST_DATA_ROW}:I{end})")
    _set(ws, f"L{total_row}", f"=SUM(L{FIRST_DATA_ROW}:L{end})")
    _set(ws, f"N{total_row}", f"=SUM(N{FIRST_DATA_ROW}:N{end})")
    _set(ws, f"O{total_row}", f'=IF(I{total_row}=0,"",N{total_row}/I{total_row})')
    ws[f"G{total_row}"].number_format = QTY_FMT
    ws[f"I{total_row}"].number_format = TOTAL_SUM_FMT
    ws[f"L{total_row}"].number_format = MONEY2_FMT
    ws[f"N{total_row}"].number_format = MONEY2_FMT
    ws[f"O{total_row}"].number_format = PCT_FMT
    _merge(ws, f"A{total_row}:F{total_row}")
    ws.row_dimensions[total_row].height = ws.row_dimensions[total_row].height or 35.5

    # Remark band (sample red note area) — user remark content
    remark = (proforma.remark or "").strip()
    if remark:
        _set(ws, f"A{remark_row}", remark)
    _merge(ws, f"A{remark_row}:J{remark_row}")

    # Payment terms
    payment = (proforma.payment_terms or "").strip() or DEFAULT_PAYMENT_TERMS
    _set(ws, f"A{payment_row}", payment)
    _set(ws, f"I{payment_row}", f"=I{total_row}/2")
    ws[f"I{payment_row}"].number_format = MONEY2_FMT

    # Keep "2. Remark：" label row from template (do not overwrite with free remark)
    if not (ws[f"A{remark_label_row}"].value or "").strip():
        _set(ws, f"A{remark_label_row}", "2. Remark：")

    # Customer signature (left); company name stays on F{sign_row} from template
    _set(ws, f"A{sign_row}", proforma.customer_name or "")

    # Print area: customer-visible A:J (K:O stay outside)
    last_print_row = max(sign_row + 5, total_row + 12)
    try:
        ws.print_area = None
    except Exception:
        pass
    ws.print_area = f"A1:J{last_print_row}"

    temps = _writeItemImages(ws, items, FIRST_DATA_ROW)
    buf = BytesIO()
    try:
        wb.save(buf)
    finally:
        for path, is_temp in temps:
            cleanupTempPath(path, is_temp)
    return buildDocumentFilename(proforma), _restoreWhitespacePreserve(buf.getvalue())


def _deletePreviousGenerated(proforma: ProformaInvoice):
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

    proforma.generation_status = ProformaInvoice.GenerationStatus.PROCESSING
    proforma.generation_error = ""
    proforma.save(update_fields=["generation_status", "generation_error", "updated_at"])

    user = None
    if user_id:
        user = User.objects.filter(pk=user_id).first()
    if user is None:
        user = proforma.created_by
    if user is None:
        user = User.objects.filter(role="admin").order_by("id").first()
    if user is None:
        proforma.generation_status = ProformaInvoice.GenerationStatus.FAILED
        proforma.generation_error = "无可用上传用户"
        proforma.save(update_fields=["generation_status", "generation_error", "updated_at"])
        return []

    try:
        filename, content = renderProformaWorkbook(proforma)
        attachment_ids = []
        with transaction.atomic():
            _deletePreviousGenerated(proforma)
            marked = filename.replace(".xlsx", f" [proforma:{proforma.id}].xlsx")
            att = StageAttachment(
                order=proforma.order,
                stage=Order.Stage.ORDER,
                original_name=marked,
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

        proforma.generation_status = ProformaInvoice.GenerationStatus.DONE
        proforma.generation_error = ""
        proforma.save(update_fields=["generation_status", "generation_error", "updated_at"])
        return attachment_ids
    except Exception as exc:
        logger.exception("generate proforma document failed proforma=%s", proforma_id)
        proforma.generation_status = ProformaInvoice.GenerationStatus.FAILED
        proforma.generation_error = str(exc)[:480]
        proforma.save(update_fields=["generation_status", "generation_error", "updated_at"])
        return []
