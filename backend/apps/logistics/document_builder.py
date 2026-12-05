"""Fill full multi-sheet xlsx workbooks from Shipment data and attach to shipping stage."""
from __future__ import annotations

import logging
import re
from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path

from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Prefetch
from django.utils import timezone
from openpyxl.drawing.image import Image as XLImage
from openpyxl.utils import get_column_letter

from apps.common.oss_storage import (
    cleanupTempPath,
    materializeStorageFile,
    scheduleStorageDeletesAfterCommit,
)
from apps.logistics.models import CompanyProfile, Shipment, ShipmentItem
from apps.orders.models import Order, StageAttachment
from apps.orders.tasks import enqueue_attachment_pdf_conversion

logger = logging.getLogger(__name__)

TEMPLATE_DIR = Path(__file__).resolve().parent / "templates" / "xlsx"

AIR_TEMPLATE = "air_workbook.xlsx"
SEA_TEMPLATE = "sea_workbook.xlsx"

AIR_CI = "2 GPft(CI)"
AIR_PL = "1 Pft(PL)"
AIR_CALC = "6.계산기"
AIR_PICTURE = "3 PICTURE(照片)"
SEA_PACK = "PACK"
SEA_COMBO = "综合"
SEA_INVOICE = "INVOICE"
SEA_UNIT_PIC = "UNIT PICTURE"
SEA_PACK_PIC = "PACKING PICTURE"
IMAGE_MAX_COUNT = 200
UNIT_PICTURE_ROW_HEIGHT = 152


def _safeName(text: str, max_len: int = 40) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]+', " ", (text or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:max_len] or "ITEM"


def buildDocumentFilename(shipment: Shipment) -> str:
    d = shipment.invoice_date or timezone.localdate()
    date_part = d.strftime("%Y%m%d")
    pay = "到付" if shipment.payment_type == Shipment.PaymentType.COLLECT else "寄付"
    customer = _safeName(
        shipment.consignee_name
        or (shipment.customer.name if shipment.customer_id else "")
        or "CUSTOMER",
        30,
    )
    items = list(shipment.items.all())
    desc = _safeName(items[0].description if items else "GOODS", 40)
    qty = sum(int(item.quantity or 0) for item in items)
    qty_part = f"{qty}PCS" if qty else "0PCS"
    if shipment.transport_mode == Shipment.TransportMode.SEA:
        pay = "B"
    return f"{date_part} {pay} {customer} {desc} {qty_part}.xlsx"


def _loadTemplate(name: str):
    import openpyxl

    path = TEMPLATE_DIR / name
    if not path.is_file():
        raise FileNotFoundError(f"Template missing: {path}")
    return openpyxl.load_workbook(path)


def _fmtDate(value) -> str:
    if not value:
        return ""
    if isinstance(value, date):
        return value.strftime("%Y-%m-%d")
    return str(value)


def _phoneLine(phone: str) -> str:
    if not phone:
        return ""
    if str(phone).upper().startswith("TEL"):
        return phone
    return f"TEL : {phone}"


def _set(ws, coord, value):
    cell = ws[coord]
    if type(cell).__name__ == "MergedCell":
        return
    cell.value = value


def _anchorBoxPixels(ws, coord):
    cell = ws[coord]
    min_col = max_col = cell.column
    min_row = max_row = cell.row
    for merged in ws.merged_cells.ranges:
        if coord in merged:
            min_col, min_row, max_col, max_row = merged.bounds
            break
    width = 0
    for col in range(min_col, max_col + 1):
        letter = get_column_letter(col)
        col_width = ws.column_dimensions[letter].width or 8.43
        width += col_width * 7 + 5
    height = 0
    for row in range(min_row, max_row + 1):
        row_height = ws.row_dimensions[row].height or 15
        height += row_height * 96 / 72
    return max(width - 8, 24), max(height - 8, 24)


def _embedPhoto(ws, file_field, anchor, temps, counter):
    if not file_field:
        return
    if counter[0] >= IMAGE_MAX_COUNT:
        logger.warning("shipment image limit %s reached", IMAGE_MAX_COUNT)
        return
    counter[0] += 1
    try:
        path, is_temp = materializeStorageFile(file_field)
    except Exception:
        logger.exception("materialize shipment image failed anchor=%s", anchor)
        return
    temps.append((path, is_temp))
    try:
        img = XLImage(path)
        box_w, box_h = _anchorBoxPixels(ws, anchor)
        width = float(img.width or 1)
        height = float(img.height or 1)
        scale = min(box_w / width, box_h / height)
        img.width = max(1, int(width * scale))
        img.height = max(1, int(height * scale))
        ws.add_image(img, anchor)
    except Exception:
        logger.exception("embed shipment image failed anchor=%s", anchor)


def _photoFile(photo):
    if photo is None or not getattr(photo, "file", None):
        return None
    return photo.file


def _ensureItemRows(ws, first_data_row: int, total_row: int, item_count: int, copy_formula_cols: list[int] | None = None):
    """
    Template has one data row at first_data_row and totals at total_row (= first+1).
    Insert extra rows so there are item_count data rows; return (last_data_row, new_total_row).
    """
    if item_count <= 0:
        return first_data_row, total_row
    extra = item_count - 1
    if extra > 0:
        ws.insert_rows(first_data_row + 1, amount=extra)
        if copy_formula_cols:
            for offset in range(1, item_count):
                src = first_data_row
                dest = first_data_row + offset
                for col in copy_formula_cols:
                    src_val = ws.cell(src, col).value
                    if isinstance(src_val, str) and src_val.startswith("="):
                        # Shift relative row refs from src -> dest by naive replace of row number
                        ws.cell(dest, col).value = src_val.replace(str(src), str(dest))
    last_data = first_data_row + item_count - 1
    new_total = last_data + 1
    return last_data, new_total


def _writeAirWorkbook(wb, shipment: Shipment, company: CompanyProfile, temps):
    ci = wb[AIR_CI]
    pl = wb[AIR_PL]
    calc = wb[AIR_CALC]
    items = list(shipment.items.all())

    # --- CI: shipper + consignee + meta + items (data source for PL shipper formulas) ---
    _set(ci, "A3", company.name)
    _set(ci, "A4", company.address)
    _set(ci, "A5", company.contact)
    _set(ci, "A6", company.phone)
    inv = shipment.invoice_no or ""
    inv_date = _fmtDate(shipment.invoice_date)
    _set(ci, "C2", f"8) No. & Date of Invoice: {inv}  {inv_date}".strip())
    _set(ci, "A7", shipment.consignee_name)
    _set(ci, "A8", shipment.consignee_address)
    _set(ci, "A9", shipment.consignee_address_ko)
    _set(ci, "A10", shipment.consignee_contact)
    _set(ci, "A11", _phoneLine(shipment.consignee_phone))
    _set(ci, "C8", f"11) B/L NO.   {shipment.bl_no}")
    _set(ci, "C12", shipment.remarks)
    _set(ci, "A17", shipment.port_of_loading)
    _set(ci, "B17", shipment.final_destination or "KOREA")
    _set(ci, "A19", shipment.vessel)
    _set(ci, "B19", _fmtDate(shipment.on_board_date))

    ci_start = 22
    _, ci_total = _ensureItemRows(ci, ci_start, 23, max(len(items), 1), copy_formula_cols=[6])
    for idx, item in enumerate(items):
        row = ci_start + idx
        cartons = item.cartons or Decimal("0")
        _set(ci, f"A{row}", f"{int(cartons)}CTNS" if cartons else "")
        _set(ci, f"B{row}", item.description)
        _set(ci, f"C{row}", item.name_cn or "")
        _set(ci, f"D{row}", float(item.quantity or 0))
        _set(ci, f"E{row}", float(item.unit_price) if item.unit_price is not None else None)
        if not (isinstance(ci.cell(row, 6).value, str) and str(ci.cell(row, 6).value).startswith("=")):
            _set(ci, f"F{row}", float(item.amount) if item.amount is not None else None)
        else:
            # ensure formula points to current row
            _set(ci, f"F{row}", f"=E{row}*D{row}")
        _set(ci, f"G{row}", item.hs_code or "")
    if items:
        end = ci_start + len(items) - 1
        _set(ci, f"D{ci_total}", f"=SUM(D{ci_start}:D{end})")
        _set(ci, f"F{ci_total}", f"=SUM(F{ci_start}:F{end})")

    # --- PL: consignee + dims + items (shipper stays formula-linked to CI) ---
    _set(pl, "C2", f"8) No. & Date of Invoice: {inv}  {inv_date}".strip())
    _set(pl, "A9", shipment.consignee_name)
    _set(pl, "A10", shipment.consignee_address)
    _set(pl, "A11", shipment.consignee_address_ko)
    _set(pl, "A12", shipment.consignee_contact)
    _set(pl, "A13", _phoneLine(shipment.consignee_phone))
    _set(pl, "C9", f"11) B/L NO.  {shipment.bl_no}")
    _set(pl, "C14", shipment.remarks)
    _set(pl, "A19", shipment.port_of_loading)
    _set(pl, "B19", shipment.final_destination or "KOREA")
    _set(pl, "A21", shipment.vessel)
    _set(pl, "B21", _fmtDate(shipment.on_board_date))

    first = items[0] if items else None
    if first:
        _set(pl, "F21", float(first.length_cm) if first.length_cm is not None else None)
        _set(pl, "G21", float(first.width_cm) if first.width_cm is not None else None)
        _set(pl, "H21", float(first.height_cm) if first.height_cm is not None else None)

    pl_start = 24
    _, pl_total = _ensureItemRows(
        pl, pl_start, 25, max(len(items), 1), copy_formula_cols=[7, 8]
    )
    for idx, item in enumerate(items):
        row = pl_start + idx
        cartons = item.cartons or Decimal("0")
        _set(pl, f"B{row}", item.description)
        _set(pl, f"C{row}", item.name_cn or "")
        _set(pl, f"D{row}", float(item.quantity or 0))
        _set(pl, f"E{row}", float(cartons))
        _set(pl, f"F{row}", float(item.gross_per_carton) if item.gross_per_carton is not None else None)
        _set(pl, f"G{row}", f"=F{row}*E{row}")
        _set(pl, f"H{row}", f"=$F$21*$G$21*$H$21/1000000*E{row}")
        _set(pl, f"I{row}", item.hs_code or "")
    if items:
        end = pl_start + len(items) - 1
        _set(pl, f"D{pl_total}", f"=SUM(D{pl_start}:D{end})")
        _set(pl, f"E{pl_total}", f"=SUM(E{pl_start}:E{end})")
        _set(pl, f"G{pl_total}", f"=SUM(G{pl_start}:G{end})")
        _set(pl, f"H{pl_total}", f"=SUM(H{pl_start}:H{end})")
        _set(pl, "A23", f'=E{pl_total}&" CTNS"')
        _set(pl, "I21", f"=F21*G21*H21*E{pl_total}")

    # Fix calculator cross-sheet refs after PL total row moved
    _set(calc, "A4", f"='{AIR_PL}'!G{pl_total}")
    _set(calc, "B4", f"='{AIR_PL}'!F21")
    _set(calc, "C4", f"='{AIR_PL}'!G21")
    _set(calc, "D4", f"='{AIR_PL}'!H21")
    _set(
        calc,
        "E4",
        f'=IF(COUNTA(A4:D4)<4,"",ROUND(\'{AIR_PL}\'!I21/6000,2))',
    )
    # Picture sheet freight formulas still point at calculator G4/G17 — unchanged
    picture = wb[AIR_PICTURE]
    counter = [0]
    _embedPhoto(picture, _photoFile(shipment.pre_pack_photo), "A6", temps, counter)
    _embedPhoto(picture, _photoFile(shipment.small_pack_photo), "C6", temps, counter)
    _embedPhoto(picture, _photoFile(shipment.large_pack_photo), "C7", temps, counter)
    return wb


def _writeSeaWorkbook(wb, shipment: Shipment, company: CompanyProfile, temps):
    pack = wb[SEA_PACK]
    combo = wb[SEA_COMBO]
    inv = wb[SEA_INVOICE]
    unit = wb[SEA_UNIT_PIC]
    pack_pic = wb[SEA_PACK_PIC]
    items = list(shipment.items.all())
    n = max(len(items), 1)

    _set(pack, "I3", _fmtDate(shipment.invoice_date) or shipment.invoice_no)
    _set(pack, "I5", shipment.payment_terms or "T/T")
    _set(pack, "A7", shipment.consignee_name)
    addr = shipment.consignee_address or ""
    if shipment.consignee_postal_code:
        addr = f"{addr} {shipment.consignee_postal_code}".strip()
    _set(pack, "A8", addr)
    phone_fax = shipment.consignee_phone or ""
    if shipment.consignee_fax:
        phone_fax = f"TEL:{shipment.consignee_phone}      FAX: {shipment.consignee_fax}"
    elif phone_fax and not str(phone_fax).upper().startswith("TEL"):
        phone_fax = f"TEL:{phone_fax}"
    _set(pack, "A9", phone_fax)
    _set(pack, "I7", shipment.delivery_terms or "EX-Work")
    _set(pack, "I9", shipment.other_references or "FTA CO")
    _set(pack, "A11", shipment.port_of_loading or "SHEKOU,CHINA")
    _set(pack, "H11", shipment.final_destination or "INCHEON KOREA")
    _set(pack, "A12", shipment.carrier)
    _set(pack, "H12", _fmtDate(shipment.on_board_date))

    pack_start = 14
    _, pack_total = _ensureItemRows(
        pack, pack_start, 15, n, copy_formula_cols=[11, 13, 15, 19, 20]
    )
    for idx, item in enumerate(items):
        row = pack_start + idx
        _set(pack, f"A{row}", idx + 1)
        _set(pack, f"B{row}", item.shipping_mark or "")
        _set(pack, f"C{row}", item.pallet_no or "")
        _set(pack, f"D{row}", item.description)
        _set(pack, f"E{row}", item.name_cn)
        _set(pack, f"F{row}", item.material)
        _set(pack, f"G{row}", item.brand)
        _set(pack, f"H{row}", item.art_no)
        _set(pack, f"I{row}", float(item.quantity or 0))
        _set(pack, f"J{row}", float(item.qty_per_carton) if item.qty_per_carton is not None else None)
        _set(pack, f"K{row}", f"=I{row}/J{row}")
        _set(pack, f"L{row}", float(item.gross_per_carton) if item.gross_per_carton is not None else None)
        _set(pack, f"M{row}", f"=L{row}*K{row}")
        _set(pack, f"N{row}", float(item.net_per_carton) if item.net_per_carton is not None else None)
        _set(pack, f"O{row}", f"=N{row}*K{row}")
        _set(pack, f"P{row}", float(item.length_cm) if item.length_cm is not None else None)
        _set(pack, f"Q{row}", float(item.width_cm) if item.width_cm is not None else None)
        _set(pack, f"R{row}", float(item.height_cm) if item.height_cm is not None else None)
        _set(pack, f"S{row}", f"=P{row}*Q{row}*R{row}/1000000")
        _set(pack, f"T{row}", f"=P{row}*Q{row}*R{row}/1000000*K{row}")
        _set(pack, f"U{row}", item.hs_code or "")
        _set(pack, f"V{row}", shipment.consignee_name or "")
        _set(pack, f"W{row}", shipment.order.order_no if shipment.order_id else "")
    if items:
        end = pack_start + len(items) - 1
        _set(pack, f"I{pack_total}", f"=SUM(I{pack_start}:I{end})")
        _set(pack, f"K{pack_total}", f"=SUM(K{pack_start}:K{end})")
        _set(pack, f"M{pack_total}", f"=SUM(M{pack_start}:M{end})")
        _set(pack, f"O{pack_total}", f"=SUM(O{pack_start}:O{end})")
        _set(pack, f"T{pack_total}", f"=SUM(T{pack_start}:T{end})")

    # Mirror item count on derived sheets so formulas cover all PACK rows
    combo_start = 14
    _, combo_total = _ensureItemRows(combo, combo_start, 15, n)
    inv_start = 16
    _, inv_total = _ensureItemRows(inv, inv_start, 17, n)
    unit_start = 2
    _ensureItemRows(unit, unit_start, 3, n)
    pic_start = 2
    _, pic_total = _ensureItemRows(pack_pic, pic_start, 3, n)

    counter = [0]
    for idx in range(n):
        prow = pack_start + idx
        crow = combo_start + idx
        irow = inv_start + idx
        urow = unit_start + idx
        picrow = pic_start + idx
        _set(combo, f"A{crow}", idx + 1)
        _set(combo, f"B{crow}", f"=PACK!D{prow}")
        _set(combo, f"C{crow}", f"=PACK!H{prow}")
        _set(combo, f"D{crow}", f"=PACK!I{prow}")
        _set(combo, f"E{crow}", f"=PACK!K{prow}")
        _set(combo, f"F{crow}", f"=PACK!M{prow}")
        _set(combo, f"G{crow}", f"=PACK!O{prow}")
        _set(combo, f"H{crow}", f"=PACK!T{prow}")
        _set(combo, f"I{crow}", f"=INVOICE!E{irow}")
        _set(combo, f"J{crow}", f"=D{crow}*I{crow}")

        _set(inv, f"A{irow}", idx + 1)
        _set(inv, f"B{irow}", f"=PACK!D{prow}")
        _set(inv, f"C{irow}", f"=PACK!H{prow}")
        _set(inv, f"D{irow}", f"=PACK!I{prow}")
        # unit price: take from shipment item when available
        if idx < len(items) and items[idx].unit_price is not None:
            _set(inv, f"E{irow}", float(items[idx].unit_price))
        _set(inv, f"F{irow}", f"=E{irow}*D{irow}")

        _set(unit, f"A{urow}", idx + 1)
        _set(unit, f"B{urow}", f"=PACK!D{prow}")
        _set(unit, f"C{urow}", f"=PACK!U{prow}")
        _set(unit, f"H{urow}", f"=PACK!E{prow}")
        _set(unit, f"I{urow}", f"=PACK!F{prow}")
        unit.row_dimensions[urow].height = UNIT_PICTURE_ROW_HEIGHT
        item = items[idx] if idx < len(items) else None
        _set(unit, f"E{urow}", item.product_use if item else "")
        if item is not None and counter[0] < IMAGE_MAX_COUNT:
            _embedPhoto(unit, _photoFile(item.product_photo), f"F{urow}", temps, counter)
            _embedPhoto(unit, _photoFile(item.inbox_photo), f"G{urow}", temps, counter)

        _set(pack_pic, f"A{picrow}", idx + 1)
        _set(pack_pic, f"B{picrow}", f"=PACK!D{prow}")
        _set(pack_pic, f"C{picrow}", f"=PACK!I{prow}")
        _set(pack_pic, f"D{picrow}", f"=PACK!K{prow}")

    if items:
        c_end = combo_start + n - 1
        i_end = inv_start + n - 1
        p_end = pic_start + n - 1
        for col, letter in [(4, "D"), (5, "E"), (6, "F"), (7, "G"), (8, "H"), (10, "J")]:
            _set(combo, f"{letter}{combo_total}", f"=SUM({letter}{combo_start}:{letter}{c_end})")
        _set(inv, f"D{inv_total}", f"=SUM(D{inv_start}:D{i_end})")
        _set(inv, f"F{inv_total}", f"=SUM(F{inv_start}:F{i_end})")
        _set(pack_pic, f"C{pic_total}", f"=SUM(C{pic_start}:C{p_end})")
        _set(pack_pic, f"D{pic_total}", f"=SUM(D{pic_start}:D{p_end})")

    # Keep company unused for sea header (often logo/image); silence lint
    _ = company
    return wb


def renderShipmentWorkbooks(shipment: Shipment) -> list[tuple[str, bytes]]:
    """Return a single (filename, bytes) workbook per shipment."""
    company = CompanyProfile.getSolo()
    filename = buildDocumentFilename(shipment)
    temps = []
    try:
        if shipment.transport_mode == Shipment.TransportMode.AIR:
            wb = _loadTemplate(AIR_TEMPLATE)
            _writeAirWorkbook(wb, shipment, company, temps)
        else:
            wb = _loadTemplate(SEA_TEMPLATE)
            _writeSeaWorkbook(wb, shipment, company, temps)

        buf = BytesIO()
        wb.save(buf)
        return [(filename, buf.getvalue())]
    finally:
        for path, is_temp in temps:
            cleanupTempPath(path, is_temp)


def _deletePreviousGenerated(shipment: Shipment):
    """Remove previously generated shipping attachments for this order tagged by shipment."""
    marker = f"[shipment:{shipment.id}]"
    qs = StageAttachment.objects.filter(
        order_id=shipment.order_id,
        stage=Order.Stage.SHIPPING,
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


def generateAndAttachDocuments(shipment_id: int, user_id: int | None) -> list[int]:
    from django.contrib.auth import get_user_model

    User = get_user_model()
    shipment = (
        Shipment.objects.select_related(
            "order",
            "customer",
            "end_customer",
            "pre_pack_photo",
            "small_pack_photo",
            "large_pack_photo",
        )
        .prefetch_related(
            Prefetch(
                "items",
                queryset=ShipmentItem.objects.select_related("product_photo", "inbox_photo"),
            )
        )
        .filter(pk=shipment_id)
        .first()
    )
    if shipment is None:
        logger.warning("generate docs skip: shipment %s missing", shipment_id)
        return []

    shipment.generation_status = Shipment.GenerationStatus.PROCESSING
    shipment.generation_error = ""
    shipment.save(update_fields=["generation_status", "generation_error", "updated_at"])

    user = None
    if user_id:
        user = User.objects.filter(pk=user_id).first()
    if user is None:
        user = shipment.created_by
    if user is None:
        user = User.objects.filter(role="admin").order_by("id").first()
    if user is None:
        shipment.generation_status = Shipment.GenerationStatus.FAILED
        shipment.generation_error = "无可用上传用户"
        shipment.save(update_fields=["generation_status", "generation_error", "updated_at"])
        return []

    try:
        files = renderShipmentWorkbooks(shipment)
        attachment_ids = []
        with transaction.atomic():
            _deletePreviousGenerated(shipment)
            for filename, content in files:
                marked = filename.replace(".xlsx", f" [shipment:{shipment.id}].xlsx")
                att = StageAttachment(
                    order=shipment.order,
                    stage=Order.Stage.SHIPPING,
                    original_name=marked,
                    file_size=len(content) if content is not None else None,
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

        shipment.generation_status = Shipment.GenerationStatus.DONE
        shipment.generation_error = ""
        shipment.save(update_fields=["generation_status", "generation_error", "updated_at"])
        return attachment_ids
    except Exception as exc:
        logger.exception("generate documents failed shipment=%s", shipment_id)
        shipment.generation_status = Shipment.GenerationStatus.FAILED
        shipment.generation_error = str(exc)[:480]
        shipment.save(update_fields=["generation_status", "generation_error", "updated_at"])
        return []
