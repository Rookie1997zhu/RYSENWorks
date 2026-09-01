"""Build blank full-workbook templates from source HAEJOO / AIER files."""
from pathlib import Path

import openpyxl

OUT = Path(__file__).resolve().parent / "templates" / "xlsx"
OUT.mkdir(parents=True, exist_ok=True)
DESKTOP = Path(r"C:\Users\ROG STRIX\Desktop")


def clear_cells(ws, coords):
    for coord in coords:
        try:
            cell = ws[coord]
            if type(cell).__name__ == "MergedCell":
                continue
            cell.value = None
        except Exception:
            pass


def clear_row(ws, row, max_col):
    for c in range(1, max_col + 1):
        cell = ws.cell(row, c)
        if type(cell).__name__ == "MergedCell":
            continue
        cell.value = None


def clear_all_images(wb):
    """Strip sample photos; users insert pictures manually after download."""
    for sheet in wb.sheetnames:
        imgs = getattr(wb[sheet], "_images", None)
        if imgs:
            imgs.clear()


def build_air():
    candidates = sorted(DESKTOP.glob("*HAEJOO*.xlsx"), key=lambda p: p.stat().st_mtime, reverse=True)
    src = None
    for p in candidates:
        wb_probe = openpyxl.load_workbook(p, read_only=True)
        names = wb_probe.sheetnames
        wb_probe.close()
        if "6.계산기" in names and "7. 요금표" in names:
            src = p
            break
    if src is None:
        raise FileNotFoundError("No HAEJOO workbook with calculator/rate sheets found")
    print("air source:", src)
    wb = openpyxl.load_workbook(src)

    ci = wb["2 GPft(CI)"]
    clear_cells(
        ci,
        [
            "C2",
            "A7", "A8", "A9", "A10", "A11", "C8", "C12",
            "A17", "B17", "A19", "B19",
            "A21", "B21", "B22", "C22", "D22", "E22", "F22", "G22",
            "D23", "F23", "A25", "B25",
        ],
    )
    ci["F22"] = "=E22*D22"
    ci["D23"] = "=SUM(D22:D22)"
    ci["F23"] = "=SUM(F22:F22)"

    pl = wb["1 Pft(PL)"]
    clear_cells(
        pl,
        [
            "C2",
            "A9", "A10", "A11", "A12", "A13", "C9", "C14",
            "A19", "B19", "A21", "B21",
            "F21", "G21", "H21",
            "B24", "C24", "D24", "E24", "F24", "G24", "H24", "I24",
        ],
    )
    pl["I21"] = "=F21*G21*H21*E25"
    pl["A23"] = '=E25&" CTNS"'
    pl["G24"] = "=F24*E24"
    pl["H24"] = "=$F$21*$G$21*$H$21/1000000*E24"
    pl["D25"] = "=SUM(D24:D24)"
    pl["E25"] = "=SUM(E24:E24)"
    pl["G25"] = "=SUM(G24:G24)"
    pl["H25"] = "=SUM(H24:H24)"
    # C21 / B29 / E29 already hold calculator formulas in the source workbook
    if not isinstance(pl["B29"].value, str) or "6.계산기" not in str(pl["B29"].value):
        pl["B29"] = "='6.계산기'!G4"
    if not isinstance(pl["E29"].value, str) or "6.계산기" not in str(pl["E29"].value):
        pl["E29"] = "='6.계산기'!G17"

    calc = wb["6.계산기"]
    # Fix prepaid <=1kg hardcoded bug: 21000 -> 95 (CNY rate table)
    calc["G17"] = (
        '=IF(F17="","",IF(F17>50,"50kg 초과",'
        "IF(F17<=1,95,INDEX('7. 요금표'!$G$2:$G$101,"
        "MATCH(CEILING(F17,0.5),'7. 요금표'!$B$2:$B$101,0)))))"
    )

    clear_all_images(wb)
    dest = OUT / "air_workbook.xlsx"
    wb.save(dest)
    print("saved", dest, "sheets", wb.sheetnames)


def build_sea():
    candidates = sorted(DESKTOP.glob("*AIER*.xlsx"), key=lambda p: p.stat().st_mtime, reverse=True)
    src = None
    for p in candidates:
        wb_probe = openpyxl.load_workbook(p, read_only=True)
        names = wb_probe.sheetnames
        wb_probe.close()
        if "PACK" in names and "综合" in names:
            src = p
            break
    if src is None:
        raise FileNotFoundError("No AIER workbook with PACK/综合 found")
    print("sea source:", src)
    wb = openpyxl.load_workbook(src)
    pack = wb["PACK"]

    # Collapse to one blank data row at 14; totals at 15
    clear_row(pack, 14, 23)
    clear_row(pack, 15, 23)
    clear_row(pack, 16, 23)
    clear_cells(pack, ["I3", "A7", "A8", "A9"])
    pack["I5"] = "T/T"
    pack["I7"] = "EX-Work"
    pack["I9"] = "FTA CO"
    pack["A11"] = "SHEKOU,CHINA"
    pack["H11"] = "INCHEON KOREA"
    pack["A14"] = 1
    pack["K14"] = "=I14/J14"
    pack["M14"] = "=L14*K14"
    pack["O14"] = "=N14*K14"
    pack["S14"] = "=P14*Q14*R14/1000000"
    pack["T14"] = "=P14*Q14*R14/1000000*K14"
    pack["I15"] = "=SUM(I14:I14)"
    pack["K15"] = "=SUM(K14:K14)"
    pack["M15"] = "=SUM(M14:M14)"
    pack["O15"] = "=SUM(O14:O14)"
    pack["T15"] = "=SUM(T14:T14)"

    combo = wb["综合"]
    clear_row(combo, 14, 11)
    clear_row(combo, 15, 11)
    clear_row(combo, 16, 11)
    clear_cells(combo, ["E3", "A7", "A8", "A9"])
    combo["E5"] = "T/T"
    combo["E7"] = "EX-Work"
    combo["E9"] = "FTA CO"
    combo["A11"] = "SHEKOU,CHINA"
    combo["C11"] = "INCHEON KOREA"
    combo["A14"] = 1
    combo["B14"] = "=PACK!D14"
    combo["C14"] = "=PACK!H14"
    combo["D14"] = "=PACK!I14"
    combo["E14"] = "=PACK!K14"
    combo["F14"] = "=PACK!M14"
    combo["G14"] = "=PACK!O14"
    combo["H14"] = "=PACK!T14"
    combo["I14"] = "=INVOICE!E16"
    combo["J14"] = "=D14*I14"
    combo["D15"] = "=SUM(D14:D14)"
    combo["E15"] = "=SUM(E14:E14)"
    combo["F15"] = "=SUM(F14:F14)"
    combo["G15"] = "=SUM(G14:G14)"
    combo["H15"] = "=SUM(H14:H14)"
    combo["J15"] = "=SUM(J14:J14)"

    inv = wb["INVOICE"]
    clear_row(inv, 16, 6)
    clear_row(inv, 17, 6)
    clear_row(inv, 18, 6)
    inv["A16"] = 1
    inv["B16"] = "=PACK!D14"
    inv["C16"] = "=PACK!H14"
    inv["D16"] = "=PACK!I14"
    inv["F16"] = "=E16*D16"
    inv["D17"] = "=SUM(D16:D16)"
    inv["F17"] = "=SUM(F16:F16)"

    # UNIT / PACKING PICTURE: keep headers; clear sample row refs to one blank row
    unit = wb["UNIT PICTURE"]
    clear_row(unit, 2, 9)
    clear_row(unit, 3, 9)
    unit["A2"] = 1
    unit["B2"] = "=PACK!D14"
    unit["C2"] = "=PACK!U14"
    unit["H2"] = "=PACK!E14"
    unit["I2"] = "=PACK!F14"

    packing_pic = wb["PACKING PICTURE"]
    clear_row(packing_pic, 2, 5)
    clear_row(packing_pic, 3, 5)
    clear_row(packing_pic, 4, 5)
    packing_pic["A2"] = 1
    packing_pic["B2"] = "=PACK!D14"
    packing_pic["C2"] = "=PACK!I14"
    packing_pic["D2"] = "=PACK!K14"
    packing_pic["C3"] = "=SUM(C2:C2)"
    packing_pic["D3"] = "=SUM(D2:D2)"

    clear_all_images(wb)
    dest = OUT / "sea_workbook.xlsx"
    wb.save(dest)
    print("saved", dest, "sheets", wb.sheetnames)


if __name__ == "__main__":
    build_air()
    build_sea()
