"""Strip leftover sample drawings/media from PI template xlsx."""
from __future__ import annotations

import re
import shutil
import tempfile
import zipfile
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent / "templates" / "xlsx" / "proforma_invoice.xlsx"


def main():
    if not TEMPLATE.is_file():
        raise SystemExit(f"missing {TEMPLATE}")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        extract = tmp_path / "xlsx"
        extract.mkdir()
        with zipfile.ZipFile(TEMPLATE, "r") as zin:
            zin.extractall(extract)

        # Remove media and drawings
        for pattern in ("xl/media/*", "xl/drawings/*"):
            for p in extract.glob(pattern):
                if p.is_file():
                    p.unlink()
                elif p.is_dir():
                    shutil.rmtree(p, ignore_errors=True)

        # Sheet drawing relationship
        sheet_rels = extract / "xl" / "worksheets" / "_rels" / "sheet1.xml.rels"
        if sheet_rels.is_file():
            text = sheet_rels.read_text(encoding="utf-8")
            text = re.sub(
                r'<Relationship[^>]*Type="[^"]*drawing"[^>]*/>',
                "",
                text,
            )
            sheet_rels.write_text(text, encoding="utf-8")

        sheet = extract / "xl" / "worksheets" / "sheet1.xml"
        if sheet.is_file():
            text = sheet.read_text(encoding="utf-8")
            text = re.sub(r"<drawing[^>]*/>", "", text)
            text = re.sub(r"<drawing[^>]*>.*?</drawing>", "", text, flags=re.S)
            sheet.write_text(text, encoding="utf-8")

        # Content types: drop Override for drawings; keep image Defaults harmless
        ct = extract / "[Content_Types].xml"
        if ct.is_file():
            text = ct.read_text(encoding="utf-8")
            text = re.sub(
                r'<Override[^>]*PartName="/xl/drawings/[^"]*"[^>]*/>',
                "",
                text,
            )
            ct.write_text(text, encoding="utf-8")

        out = tmp_path / "out.xlsx"
        with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zout:
            for path in extract.rglob("*"):
                if path.is_file():
                    zout.write(path, path.relative_to(extract).as_posix())
        shutil.copy2(out, TEMPLATE)

    # Verify
    with zipfile.ZipFile(TEMPLATE, "r") as z:
        names = z.namelist()
    media = [n for n in names if n.startswith("xl/media/")]
    drawings = [n for n in names if n.startswith("xl/drawings/")]
    print("saved", TEMPLATE)
    print("media left", media)
    print("drawings left", drawings)


if __name__ == "__main__":
    main()
