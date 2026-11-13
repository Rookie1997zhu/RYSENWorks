# -*- coding: utf-8 -*-
"""One-shot: clean customer sample into ordersheet_template.xlsx."""
from __future__ import annotations

from pathlib import Path

import openpyxl
from openpyxl.utils.cell import coordinate_to_tuple

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]  # easy ERP
SRC = REPO / "RY-DL-HM-26-001X HKM(HONG KYUNG MIN) LIGHT STICK PART 35SET.xlsx"
OUT = HERE / "templates" / "xlsx" / "ordersheet_template.xlsx"


def clear_coord(ws, coord: str):
    cell = ws[coord]
    if type(cell).__name__ == "MergedCell":
        row, col = coordinate_to_tuple(coord)
        for merged in ws.merged_cells.ranges:
            if (
                merged.min_row <= row <= merged.max_row
                and merged.min_col <= col <= merged.max_col
            ):
                ws.cell(merged.min_row, merged.min_col).value = None
                return
        return
    cell.value = None


def main():
    if not SRC.is_file():
        raise SystemExit(f"sample missing: {SRC}")
    wb = openpyxl.load_workbook(SRC)
    keep = wb.worksheets[0]
    for name in list(wb.sheetnames):
        if wb[name] is not keep:
            del wb[name]
    keep.title = "Sheet1"
    keep._images = []
    if hasattr(keep, "_drawing"):
        keep._drawing = None

    for coord in (
        "D2",
        "E2",
        "F2",
        "G2",
        "H2",
        "A5",
        "B5",
        "D5",
        "E5",
        "F5",
        "G5",
        "H5",
        "A6",
        "B6",
        "D6",
        "E6",
        "F6",
        "G6",
        "H6",
        "A9",
    ):
        clear_coord(keep, coord)

    # Unmerge everything from data row downward, then rebuild structure with 1 prototype.
    for ref in [str(r) for r in list(keep.merged_cells.ranges) if r.max_row >= 5]:
        try:
            keep.unmerge_cells(ref)
        except Exception:
            pass

    keep.delete_rows(6, 1)

    # prototype data row merges
    keep.merge_cells("B5:C5")
    keep.merge_cells("H5:I5")
    # Design Issue: label row 7, content 8-10 (after deleting one sample row)
    keep.merge_cells("A7:I7")
    keep.merge_cells("A8:I10")
    keep["A7"].value = "Design Issue"
    keep["A8"].value = None

    try:
        keep.print_area = "Sheet1!$A$1:$I$10"
    except Exception:
        keep.print_area = "A1:I10"

    OUT.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
