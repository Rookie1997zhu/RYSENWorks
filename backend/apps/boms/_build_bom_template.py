"""Build bom_template.xlsx (14 columns with dedicated image column).

Run: python -m apps.boms._build_bom_template
"""
from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, Side
from openpyxl.utils import get_column_letter


OUT = Path(__file__).resolve().parent / "templates" / "xlsx" / "bom_template.xlsx"

HEADERS = [
    ("A", "NO"),
    ("B", "品名\n(Part)"),
    ("C", "图片"),
    ("D", "规格/演变\n(Description)"),
    ("E", "交货期材料\n(DWG, Specitication)"),
    ("F", "Ref. No"),
    ("G", "数量"),
    ("H", "单价(Unit)"),
    ("I", "单价总和\n(Total)"),
    ("J", "내용"),
    ("K", "Vendor 1"),
    ("L", "Person In \nCharge"),
    ("M", "Tel"),
    ("N", "注"),
]

COL_WIDTHS = {
    "A": 6,
    "B": 18,
    "C": 16,
    "D": 36,
    "E": 18,
    "F": 12,
    "G": 8,
    "H": 12,
    "I": 12,
    "J": 10,
    "K": 18,
    "L": 12,
    "M": 14,
    "N": 12,
}

THIN = Border(
    left=Side(style="thin"),
    right=Side(style="thin"),
    top=Side(style="thin"),
    bottom=Side(style="thin"),
)


def build():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "BOM"

    ws.merge_cells("A1:N1")
    ws["A1"] = "{TITLE}"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A1"].alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 28

    ws.merge_cells("A2:G2")
    ws["A2"] = "※ 产品变更 Code  (A: 企业制定     B: 企业可能变更     C: 讨论后可能变更)"
    ws["H2"] = "{VERSION}"
    ws["I2"] = "{DOC_DATE}"
    ws["N2"] = "{AUTHOR}"
    ws.row_dimensions[2].height = 22

    # Header rows 3-4: China spans H3:I3, sub-headers in H4/I4
    for col, label in HEADERS:
        cell = ws[f"{col}3"]
        cell.value = label
        cell.alignment = Alignment(wrap_text=True, horizontal="center", vertical="center")
        cell.font = Font(bold=True, size=9)
        cell.border = THIN
        ws[f"{col}4"].border = THIN

    ws.merge_cells("H3:I3")
    ws["H3"] = "China"
    ws["H3"].alignment = Alignment(horizontal="center", vertical="center")
    ws["H3"].font = Font(bold=True, size=9)
    ws["H4"] = "单价(Unit)"
    ws["I4"] = "单价总和\n(Total)"
    for col in ("H", "I"):
        ws[f"{col}4"].alignment = Alignment(wrap_text=True, horizontal="center", vertical="center")
        ws[f"{col}4"].font = Font(bold=True, size=8)
        ws[f"{col}4"].border = THIN

    # Restore A-G / J-N labels spanning 3-4 where China is only H-I
    for col in list("ABCDEFG") + list("JKLMN"):
        ws.merge_cells(f"{col}3:{col}4")

    ws.row_dimensions[3].height = 20
    ws.row_dimensions[4].height = 28

    # Sample data row 5
    ws["A5"] = 1
    ws["B5"] = ""
    ws["D5"] = ""
    ws["G5"] = 0
    ws["H5"] = 0
    ws["I5"] = "=G5*H5"
    for col_idx in range(1, 15):
        ws.cell(5, col_idx).border = THIN
        ws.cell(5, col_idx).alignment = Alignment(wrap_text=True, vertical="center")
    ws.row_dimensions[5].height = 60

    # Summary block starting at row 7 (row 6 blank spacer)
    # After dynamic insert, builder will relocate these.
    ws["H7"] = "mc"
    ws["I7"] = "=SUM(I5:I5)"
    ws["J7"] = "▶ K Price"
    ws["K7"] = ""

    ws["H9"] = "Sale Price"
    ws["I9"] = 0
    ws["J9"] = "▶ K Price"
    ws["K9"] = ""

    ws["H10"] = "Unit benefit"
    ws["I10"] = ""
    ws["J10"] = "▶ K Price"
    ws["K10"] = ""

    ws["H11"] = "Q'ty"
    ws["I11"] = 0
    ws["J11"] = "Exchange"
    ws["K11"] = 0

    ws["J12"] = "Magin Rate"
    ws["K12"] = ""

    ws["H13"] = "Total Benefit"
    ws["I13"] = ""
    ws["J13"] = "▶ K Price"
    ws["K13"] = ""

    for col, width in COL_WIDTHS.items():
        ws.column_dimensions[col].width = width

    ws.print_title_rows = "1:4"
    wb.save(OUT)
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    build()
