"""Derive bom_template.xlsx from the customer's original Part List workbook.

The source workbook carries a custom theme (its greens, blacks and the "mc"
highlight are theme/indexed colours), so rebuilding the sheet from a blank
workbook can never reproduce the exact palette. Instead we open the original,
strip its content, and keep the styling intact.

Transform applied to sheet "01 SYSTEM ASS'Y":
  - drop the other sheets and every embedded picture
  - delete all item rows except two, kept as style prototypes the document
    builder clones per BOM line: one section header row and one item row
  - insert a "图片" column at C so pictures no longer overlap the description
  - blank out the sample values, leaving placeholders for the header block

Run (source path required, the 4MB original is not checked in):
    python -m apps.boms._build_bom_template "<path to original .xlsx>"
"""
from __future__ import annotations

import sys
from copy import copy
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, PatternFill
from openpyxl.utils import column_index_from_string, get_column_letter
from openpyxl.utils.cell import range_boundaries

OUT = Path(__file__).resolve().parent / "templates" / "xlsx" / "bom_template.xlsx"

SOURCE_SHEET = "01 SYSTEM ASS'Y"
DEFAULT_SOURCE = Path.home() / "Desktop" / (
    "SELFME(BLANK) UV TOOTH STERILIZATION CASE PART LIST v2.3M(FINAL)-260817.xlsx"
)

# Row map of the original sheet.
SRC_FIRST_ITEM_ROW = 5  # two pre-amble rows, then groups and items through 29
SRC_GROUP_ROW = 7  # the "Packing" section header row
SRC_ITEM_ROW = 8  # a plain item row
SRC_LAST_ITEM_ROW = 29

# Column inserted for item pictures (1-based, becomes column C).
IMAGE_COL = 3
IMAGE_COL_WIDTH = 16.0

GROUP_PROTO_ROW = 5
ITEM_PROTO_ROW = 6
GROUP_ROW_HEIGHT = 25.75
ITEM_ROW_HEIGHT = 30.65
TITLE_PLACEHOLDER = "{TITLE}"
# Indexed greens vanish on merge partners in some Excel/WPS builds; pin RGB.
HEADER_GREEN = PatternFill("solid", fgColor="FF92D050")


def _shiftRange(ref: str) -> str:
    """Shift a merged range one column right for columns at/after IMAGE_COL."""
    start_col, start_row, end_col, end_row = range_boundaries(ref)
    if start_col >= IMAGE_COL:
        start_col += 1
    if end_col >= IMAGE_COL:
        end_col += 1
    return (
        f"{get_column_letter(start_col)}{start_row}:"
        f"{get_column_letter(end_col)}{end_row}"
    )


def _stripSheets(wb):
    for name in list(wb.sheetnames):
        if name != SOURCE_SHEET:
            del wb[name]
    ws = wb[SOURCE_SHEET]
    ws.title = "BOM"
    ws._images = []
    # Original workbook pointed firstSheet/activeTab at the middle sheet; after
    # deleting the others those indexes are out of range and Excel prompts repair.
    try:
        wb.active = ws
        if wb.views:
            wb.views[0].firstSheet = 0
            wb.views[0].activeTab = 0
    except Exception:
        pass
    return ws


def _reduceToPrototypeRows(ws):
    """Keep one section-header row and one item row as style prototypes."""
    for ref in [str(r) for r in ws.merged_cells.ranges]:
        top = range_boundaries(ref)[1]
        if top >= SRC_FIRST_ITEM_ROW:
            ws.unmerge_cells(ref)

    ws.delete_rows(SRC_ITEM_ROW + 1, SRC_LAST_ITEM_ROW - SRC_ITEM_ROW)
    ws.delete_rows(SRC_FIRST_ITEM_ROW, SRC_GROUP_ROW - SRC_FIRST_ITEM_ROW)

    for row in (GROUP_PROTO_ROW, ITEM_PROTO_ROW):
        for cell in ws[row]:
            cell.value = None


def _insertImageColumn(ws):
    widths = {
        key: dim.width for key, dim in ws.column_dimensions.items() if dim.width
    }
    # Unmerge first: insert_cols leaves the placeholder cells of a merged range
    # out of sync, and unmerge_cells would then fail on the missing coordinates.
    merges = [str(r) for r in ws.merged_cells.ranges]
    for ref in merges:
        ws.unmerge_cells(ref)

    ws.insert_cols(IMAGE_COL)

    for ref in merges:
        ws.merge_cells(_shiftRange(ref))
    ws.merge_cells(
        start_row=3, start_column=IMAGE_COL, end_row=4, end_column=IMAGE_COL
    )

    for key in list(ws.column_dimensions.keys()):
        del ws.column_dimensions[key]
    for key, width in widths.items():
        idx = column_index_from_string(key)
        target = idx + 1 if idx >= IMAGE_COL else idx
        ws.column_dimensions[get_column_letter(target)].width = width
    ws.column_dimensions[get_column_letter(IMAGE_COL)].width = IMAGE_COL_WIDTH

    # The inserted column starts unstyled; borrow 品名's style row by row.
    src_col = IMAGE_COL - 1
    for row in range(1, ws.max_row + 1):
        ws.cell(row, IMAGE_COL)._style = copy(ws.cell(row, src_col)._style)

    # 规格 was the tail of the section name's merged range in the source, so
    # unmerging left it bare. The builder re-merges 品名..规格 per section row;
    # give both cells the band style so the row stays solid regardless.
    band = ws.cell(GROUP_PROTO_ROW, 2)._style
    for col in (IMAGE_COL, IMAGE_COL + 1):
        ws.cell(GROUP_PROTO_ROW, col)._style = copy(band)


def _fixRowHeights(ws):
    """delete_rows leaves row_dimensions on their original indexes."""
    for row in list(ws.row_dimensions.keys()):
        del ws.row_dimensions[row]
    ws.row_dimensions[1].height = 42.5
    ws.row_dimensions[2].height = 23.0
    ws.row_dimensions[4].height = 32.0
    ws.row_dimensions[GROUP_PROTO_ROW].height = GROUP_ROW_HEIGHT
    ws.row_dimensions[ITEM_PROTO_ROW].height = ITEM_ROW_HEIGHT


def _paintMergePartners(ws):
    """Restyle header merges with solid RGB green; keep H3/I3 unmerged to avoid white gaps."""
    header_merges = [
        str(r) for r in ws.merged_cells.ranges
        if range_boundaries(str(r))[1] >= 3 and range_boundaries(str(r))[3] <= 4
    ]
    for ref in header_merges:
        ws.unmerge_cells(ref)

    for row in (3, 4):
        for col in range(1, 15):
            cell = ws.cell(row, col)
            cell.fill = HEADER_GREEN
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            if ws.cell(3, 2).border:
                cell.border = copy(ws.cell(3, 2).border)

    for ref in header_merges:
        if ref.upper() == "H3:I3":
            continue
        ws.merge_cells(ref)
    ws["H3"].value = "China"
    ws["I3"].value = None
    ws["H3"].alignment = Alignment(horizontal="center", vertical="center")
    ws["I3"].alignment = Alignment(horizontal="center", vertical="center")


def _writeHeaderAndSummary(ws):
    ws.cell(3, IMAGE_COL).value = "图片"
    for row in (3, 4):
        cell = ws.cell(row, IMAGE_COL)
        cell.fill = HEADER_GREEN
        cell.font = copy(ws.cell(3, 2).font)
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = copy(ws.cell(3, 2).border)

    ws["A1"] = TITLE_PLACEHOLDER
    for coord in ("J2", "K2", "M2"):
        ws[coord].value = None
    ws["K2"].number_format = "General"

    last = ITEM_PROTO_ROW
    ws[f"I{last}"] = f"=G{last}*H{last}"

    mc_row = last + 2
    ws[f"I{mc_row}"] = f"=SUM(I{GROUP_PROTO_ROW}:I{last})"
    ws[f"I{last + 4}"] = None  # Sale Price, filled per BOM
    ws[f"I{last + 5}"] = f"=I{last + 4}-I{mc_row}"
    ws[f"I{last + 6}"] = None  # Q'ty
    ws[f"I{last + 8}"] = f"=I{last + 5}*I{last + 6}"

    _paintMergePartners(ws)


def build(source: Path):
    if not source.is_file():
        raise SystemExit(f"Source workbook not found: {source}")
    OUT.parent.mkdir(parents=True, exist_ok=True)

    wb = openpyxl.load_workbook(source)
    ws = _stripSheets(wb)
    _reduceToPrototypeRows(ws)
    _insertImageColumn(ws)
    _fixRowHeights(ws)
    _writeHeaderAndSummary(ws)

    wb.save(OUT)
    print(f"Wrote {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_SOURCE
    build(src)
