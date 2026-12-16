"""订单台账导出为带样式的 Excel。"""

import io
import logging
from datetime import date
from decimal import Decimal

from django.core.files.storage import default_storage
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.drawing.image import Image as SheetImage
from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, OneCellAnchor
from openpyxl.drawing.xdr import XDRPositiveSize2D
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.utils.units import pixels_to_EMU
from PIL import Image

logger = logging.getLogger(__name__)

TEXTS = {
    "zh": {
        "title": "订单台账",
        "exported": "导出日期",
        "years": "年份",
        "count": "笔数",
        "orderTotal": "订单金额合计",
        "paidTotal": "已收款",
        "balanceTotal": "未付合计",
        "subtotal": "{name} 小计 · {count}笔",
        "total": "合计 · {count}笔",
        "draft": "草稿",
        "paid": "已付",
        "partial": "部分付款",
        "unpaid": "未付",
        "times": "（{count}笔）",
        "vouchers": "{count} 个",
        "columns": [
            "订单编号", "下单日期", "客户名称", "图片", "品名", "出货数量", "订单金额",
            "已付金额", "付款日期", "未付金额", "付款状态", "出货日期", "备注", "汇款凭证",
        ],
    },
    "ko": {
        "title": "주문 원장",
        "exported": "내보낸 날짜",
        "years": "연도",
        "count": "건수",
        "orderTotal": "주문 금액 합계",
        "paidTotal": "입금액",
        "balanceTotal": "미수 합계",
        "subtotal": "{name} 소계 · {count}건",
        "total": "합계 · {count}건",
        "draft": "초안",
        "paid": "입금 완료",
        "partial": "부분 결제",
        "unpaid": "미입금",
        "times": " ({count}회)",
        "vouchers": "{count}개",
        "columns": [
            "주문번호", "주문일", "고객명", "이미지", "품명", "출하 수량", "주문 금액",
            "입금액", "입금일", "미수 금액", "입금 상태", "출하일", "비고", "송금 증빙",
        ],
    },
}

WIDTHS = [18, 12, 24, 10, 36, 11, 15, 15, 18, 15, 12, 12, 26, 10]
IMAGE_COL = 3  # 从 0 起：第 4 列
MONEY_COLS = (7, 8, 10)
CENTER_COLS = (2, 9, 11, 12, 14)
MONEY_FORMAT = '¥#,##0.00;[Red]-¥#,##0.00'
ROW_HEIGHT = 36  # pt，约 48px
THUMB = (56, 42)  # px

ACCENT = "123B3A"
_thin = Side(style="thin", color="D9E2E2")
BORDER = Border(left=_thin, right=_thin, top=_thin, bottom=_thin)
HEAD_FILL = PatternFill("solid", fgColor=ACCENT)
SUB_FILL = PatternFill("solid", fgColor="E8F1F0")
TOTAL_FILL = PatternFill("solid", fgColor="CFE3E0")
ZEBRA_FILL = PatternFill("solid", fgColor="F8FAFB")
STATUS_STYLE = {
    "paid": ("E3F4E8", "1E7A3C"),
    "partial": ("FDF0DA", "9A5B00"),
    "unpaid": ("FCE8EC", "A8243F"),
}


def _number(value):
    return None if value is None else float(Decimal(value))


def _day(value):
    return date.fromisoformat(value) if value else None


def _text(cell, value):
    """文字一律按文本写入，避免以 = 开头的备注被当成公式。"""
    cell.value = value
    if isinstance(value, str):
        cell.data_type = "s"


def _values(row, texts):
    paidOn = _day(row["paid_on"])
    if row["payment_count"] > 1:
        paidOn = f"{row['paid_on'] or '—'}{texts['times'].format(count=row['payment_count'])}"
    return [
        row["order_no"],
        _day(row["order_date"]),
        row["customer_name"],
        None,
        row["name"],
        row["shipped_qty"],
        _number(row["amount"]),
        _number(row["paid"]),
        paidOn,
        _number(row["balance"]),
        texts[row["pay_status"]],
        _day(row["shipped_on"]),
        row["note"],
        texts["vouchers"].format(count=row["voucher_count"]) if row["voucher_count"] else None,
    ]


def _writeRow(ws, line, values, fill=None, bold=False):
    for index, value in enumerate(values, start=1):
        cell = ws.cell(line, index)
        _text(cell, value)
        cell.border = BORDER
        cell.font = Font(bold=bold, size=10, color="1B2B32")
        if fill:
            cell.fill = fill
        horizontal = "center" if index in CENTER_COLS else None
        if index in MONEY_COLS:
            cell.number_format = MONEY_FORMAT
            horizontal = "right"
        elif index == 6:
            cell.number_format = "#,##0"
            horizontal = "right"
        elif isinstance(value, date):
            cell.number_format = "yyyy-mm-dd"
        cell.alignment = Alignment(horizontal=horizontal, vertical="center", wrap_text=index in (3, 5, 13))


def _addThumb(ws, line, objectName):
    """缩略图再缩到格子大小嵌进去；读不到就留空，不影响导出。"""
    if not objectName:
        return
    try:
        with default_storage.open(objectName, "rb") as fh:
            picture = Image.open(io.BytesIO(fh.read()))
            picture.load()
        picture = picture.convert("RGB")
        picture.thumbnail((THUMB[0] * 2, THUMB[1] * 2), Image.Resampling.LANCZOS)  # 两倍像素，放大看也清楚
        buffer = io.BytesIO()
        picture.save(buffer, format="PNG")
        buffer.seek(0)
        image = SheetImage(buffer)
    except Exception:
        logger.warning("ledger export: thumbnail unreadable name=%s", objectName, exc_info=True)
        return
    scale = min(THUMB[0] / picture.width, THUMB[1] / picture.height)
    width, height = int(picture.width * scale), int(picture.height * scale)
    cellWidth, cellHeight = WIDTHS[IMAGE_COL] * 7 + 5, int(ROW_HEIGHT * 4 / 3)
    marker = AnchorMarker(
        col=IMAGE_COL,
        row=line - 1,
        colOff=pixels_to_EMU(max((cellWidth - width) // 2, 1)),
        rowOff=pixels_to_EMU(max((cellHeight - height) // 2, 1)),
    )
    image.anchor = OneCellAnchor(_from=marker, ext=XDRPositiveSize2D(pixels_to_EMU(width), pixels_to_EMU(height)))
    ws.add_image(image)


def _sum(rows, key):
    return float(sum((Decimal(r[key]) for r in rows if r[key] is not None), Decimal("0")))


def _sumRow(label, rows):
    values = [None] * len(WIDTHS)
    values[0] = label
    values[6], values[7], values[9] = _sum(rows, "amount"), _sum(rows, "paid"), _sum(rows, "balance")
    return values


def _pick(groups, orderIds):
    """按页面传来的顺序挑出订单，仍按客户分组。"""
    rows = {row["order_id"]: (group, row) for group in groups for row in group["rows"]}
    picked = {}
    for orderId in orderIds:
        if orderId not in rows:
            continue
        group, row = rows[orderId]
        picked.setdefault(group["customer_id"], (group["customer_name"], []))[1].append(row)
    return list(picked.values())


def buildLedgerWorkbook(groups, options) -> bytes:
    texts = TEXTS[options["lang"]]
    picked = _pick(groups, options["order_ids"])
    everything = [row for _, rows in picked for row in rows]
    last = get_column_letter(len(WIDTHS))

    wb = Workbook()
    ws = wb.active
    ws.title = texts["title"]
    ws.sheet_view.showGridLines = False
    for index, width in enumerate(WIDTHS, start=1):
        ws.column_dimensions[get_column_letter(index)].width = width

    years = str(options["year_from"])
    if options["year_to"] != options["year_from"]:
        years = f"{years} – {options['year_to']}"
    banner = [
        (texts["title"], Font(bold=True, size=18, color=ACCENT), 30),
        (
            f"{texts['years']}：{years}    {texts['count']}：{len(everything)}    "
            f"{texts['exported']}：{timezone.localdate().isoformat()}",
            Font(size=10, color="6B7A80"),
            18,
        ),
        (
            f"{texts['orderTotal']}  ¥{_sum(everything, 'amount'):,.2f}        "
            f"{texts['paidTotal']}  ¥{_sum(everything, 'paid'):,.2f}        "
            f"{texts['balanceTotal']}  ¥{_sum(everything, 'balance'):,.2f}",
            Font(bold=True, size=12, color="1B2B32"),
            24,
        ),
    ]
    for line, (value, font, height) in enumerate(banner, start=1):
        ws.merge_cells(f"A{line}:{last}{line}")
        cell = ws.cell(line, 1)
        _text(cell, value)
        cell.font = font
        cell.alignment = Alignment(vertical="center")
        ws.row_dimensions[line].height = height

    head = len(banner) + 1
    for index, value in enumerate(texts["columns"], start=1):
        cell = ws.cell(head, index, value)
        cell.font = Font(bold=True, size=10, color="FFFFFF")
        cell.fill = HEAD_FILL
        cell.border = BORDER
        cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[head].height = 24
    ws.freeze_panes = f"B{head + 1}"

    line = head
    for customer, rows in picked:
        for position, row in enumerate(rows):
            line += 1
            _writeRow(ws, line, _values(row, texts), fill=ZEBRA_FILL if position % 2 else None)
            ws.row_dimensions[line].height = ROW_HEIGHT
            fill, color = STATUS_STYLE[row["pay_status"]]
            status = ws.cell(line, 11)
            status.fill = PatternFill("solid", fgColor=fill)
            status.font = Font(bold=True, size=10, color=color)
            if row["amount_source"] == "pi_draft" and row["amount"] is not None:
                ws.cell(line, 7).number_format = f'"{texts["draft"]} "¥#,##0.00'
            _addThumb(ws, line, row["cover_image_url"])
        line += 1
        _writeRow(ws, line, _sumRow(texts["subtotal"].format(name=customer, count=len(rows)), rows), SUB_FILL, True)
        ws.merge_cells(f"A{line}:E{line}")
        ws.row_dimensions[line].height = 22

    line += 1
    _writeRow(ws, line, _sumRow(texts["total"].format(count=len(everything)), everything), TOTAL_FILL, True)
    ws.merge_cells(f"A{line}:E{line}")
    ws.row_dimensions[line].height = 26
    for index in range(1, len(WIDTHS) + 1):
        ws.cell(line, index).border = Border(top=Side(style="medium", color=ACCENT), bottom=_thin, left=_thin, right=_thin)

    # 打印：横向、一页宽、每页重复表头
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_title_rows = f"{head}:{head}"
    ws.page_margins.left = ws.page_margins.right = 0.3

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
