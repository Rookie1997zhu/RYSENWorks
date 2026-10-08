"""读取采购来料 Excel：只选年份最大的「采购物料」工作表。"""

from __future__ import annotations

import re
import zipfile
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from apps.material_arrivals.models import ArrivalRow

MAX_ROWS = 20000
HEADER_SCAN_ROWS = 5

SHEET_PATTERN = re.compile(r"(20\d{2})年.*采购物料")

# 表头按换行前的中文匹配。别名兼容往年写法，当前 2026 表不依赖别名。
HEADER_ALIASES = {
    "客户订单编号": "customer_order_no",
    "采购单编号": "po_no",
    "订单日期": "order_date",
    "物料名称": "part_name",
    "规格型号": "specification",
    "单价": "unit_price",
    "总价": "total_price",
    "订货数量": "order_qty",
    "交货数量": "delivered_qty",
    "延期数量": "delay_qty",
    "计划交货日期": "plan_date",
    "供应商": "supplier",
    "供应商名称": "supplier",
}

REQUIRED_LABELS = (
    "客户订单编号",
    "采购单编号",
    "订单日期",
    "物料名称",
    "规格型号",
    "单价",
    "总价",
    "订货数量",
    "交货数量",
    "延期数量",
    "计划交货日期",
    "供应商",
)

DATE_FIELDS = {"order_date", "plan_date"}
DECIMAL_FIELDS = {"unit_price", "total_price", "order_qty", "delivered_qty", "delay_qty"}
TEXT_FIELDS = {"customer_order_no", "po_no", "part_name", "specification", "supplier"}
TEXT_LIMITS = {
    "customer_order_no": 64,
    "po_no": 64,
    "part_name": 200,
    "supplier": 200,
}


class ArrivalImportError(Exception):
    def __init__(self, code, message, errors=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.errors = errors or {}


def header_label(value) -> str:
    text = str(value or "").replace("\r", "\n").split("\n", 1)[0].strip()
    return text


def select_sheet_name(names: list[str]) -> str:
    best_year = -1
    best_name = ""
    for name in names:
        matched = SHEET_PATTERN.search(name or "")
        if not matched:
            continue
        year = int(matched.group(1))
        if year > best_year:
            best_year = year
            best_name = name
    if not best_name:
        shown = "、".join(names[:30]) or "（空）"
        raise ArrivalImportError(
            "ARRIVAL_IMPORT_SHEET_NOT_FOUND",
            "未找到采购物料工作表",
            errors={"sheets": shown},
        )
    return best_name


def arrival_status(order_qty, delivered_qty) -> str:
    ordered = order_qty if isinstance(order_qty, Decimal) else None
    delivered = delivered_qty if isinstance(delivered_qty, Decimal) else None
    if delivered is None or delivered <= 0:
        return ArrivalRow.Status.PENDING
    if ordered is None or delivered >= ordered:
        return ArrivalRow.Status.COMPLETE
    return ArrivalRow.Status.PARTIAL


def _parse_decimal(value, places):
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise ValueError("not a number")
    if isinstance(value, float):
        return Decimal(format(value, f".{places}f"))
    if isinstance(value, (int, Decimal)):
        return Decimal(str(value))
    text = str(value).strip().replace(",", "")
    if not text:
        return None
    return Decimal(text)


def _parse_date(value):
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"):
        try:
            return datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
    raise ValueError("not a date")


def map_header(cells) -> dict[str, int]:
    mapping = {}
    for index, cell in enumerate(cells):
        label = header_label(cell)
        field = HEADER_ALIASES.get(label)
        if field and field not in mapping:
            mapping[field] = index
    return mapping


def missing_labels(mapping: dict[str, int]) -> list[str]:
    missing = []
    for label in REQUIRED_LABELS:
        if HEADER_ALIASES[label] not in mapping:
            missing.append(label)
    return missing


def parse_workbook(content: bytes) -> dict:
    try:
        workbook = load_workbook(BytesIO(content), read_only=True, data_only=True)
    except (InvalidFileException, OSError, ValueError, zipfile.BadZipFile) as exc:
        raise ArrivalImportError("ARRIVAL_IMPORT_FILE_INVALID", "无法读取该 Excel 文件") from exc
    try:
        names = list(workbook.sheetnames)
        sheet_name = select_sheet_name(names)
        sheet = workbook[sheet_name]
        header_row = None
        mapping = None
        best = {}
        for index, row in enumerate(sheet.iter_rows(min_row=1, max_row=HEADER_SCAN_ROWS, values_only=True), start=1):
            found = map_header(row)
            if len(found) > len(best):
                best = found
            if not missing_labels(found):
                header_row = index
                mapping = found
                break
        if mapping is None:
            raise ArrivalImportError(
                "ARRIVAL_IMPORT_HEADER_MISSING",
                "采购物料表缺少必需列",
                errors={"columns": missing_labels(best)},
            )
        rows = []
        problems = []
        for row_no, row in enumerate(sheet.iter_rows(min_row=header_row + 1, values_only=True), start=header_row + 1):
            parsed, problem = _parse_row(row, mapping, row_no)
            if problem:
                problems.append(problem)
                continue
            if parsed is None:
                continue
            rows.append(parsed)
            if len(rows) > MAX_ROWS:
                raise ArrivalImportError("ARRIVAL_IMPORT_FILE_INVALID", f"来料行数超过 {MAX_ROWS}")
        return {"sheet_name": sheet_name, "rows": rows, "problems": problems[:50], "problem_count": len(problems)}
    finally:
        workbook.close()


def _cell(row, mapping, field):
    index = mapping[field]
    if index >= len(row):
        return None
    return row[index]


def _parse_row(row, mapping, row_no):
    order_no = _text(_cell(row, mapping, "customer_order_no"), "customer_order_no")
    part_name = _text(_cell(row, mapping, "part_name"), "part_name")
    if not order_no and not part_name:
        return None, None
    item = {
        "row_no": row_no,
        "customer_order_no": order_no,
        "po_no": _text(_cell(row, mapping, "po_no"), "po_no"),
        "part_name": part_name,
        "specification": _text(_cell(row, mapping, "specification"), "specification"),
        "supplier": _text(_cell(row, mapping, "supplier"), "supplier"),
    }
    try:
        for field in DATE_FIELDS:
            item[field] = _parse_date(_cell(row, mapping, field))
        for field in DECIMAL_FIELDS:
            places = 6 if field in {"unit_price", "total_price"} else 4
            item[field] = _parse_decimal(_cell(row, mapping, field), places)
    except (InvalidOperation, ValueError):
        return None, {"row_no": row_no, "message": "日期或数量无法识别"}
    item["status"] = arrival_status(item["order_qty"], item["delivered_qty"])
    return item, None


def _text(value, field) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        text = str(int(value))
    elif isinstance(value, int):
        text = str(value)
    else:
        text = str(value).strip()
    limit = TEXT_LIMITS.get(field)
    if limit and len(text) > limit:
        return text[:limit]
    return text
