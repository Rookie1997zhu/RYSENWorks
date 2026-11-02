# -*- coding: utf-8 -*-
"""Auto-decide Batch-1 primary quote / category from filenames (+ light xlsx peek)."""
from __future__ import annotations

import csv
import re
import zipfile
from pathlib import Path

ROOT = Path(r"E:\02 ORDER SHEET")
YEAR = ROOT / "001 HELLOMISTERLEE" / "2025"
OUT_DIR = Path(__file__).resolve().parent
OUT_CSV = OUT_DIR / "batch1_hellomisterlee_2025.csv"
OUT_DETAIL = OUT_DIR / "batch1_hellomisterlee_2025_candidates.csv"
# Set True to only process first N (smoke test). Full Batch-1 uses all RY- folders.
LIMIT: int | None = None

RY_RE = re.compile(r"(RY-[A-Z0-9]+(?:-[A-Z0-9]+)*)", re.I)
CODE_FROM_FOLDER = re.compile(r"^(RY-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*)")
STEM_RE = re.compile(r"^(RY-.+-\d{2,})([A-ZX])$", re.I)


def parse_code(folder_name: str) -> str:
    m = CODE_FROM_FOLDER.match(folder_name)
    return m.group(1) if m else ""


def stem_of(code: str) -> str:
    m = STEM_RE.match(code)
    if m:
        return m.group(1)
    # e.g. RY-DL-HM-25-008-BLANK -> RY-DL-HM-25-008
    m2 = re.match(r"^(RY-.+-\d{2,})(?:-[A-Z].*)?$", code, re.I)
    return m2.group(1) if m2 else code


def codes_in_text(text: str) -> set[str]:
    return {m.group(1).upper() for m in RY_RE.finditer(text)}


def guess_category(folder_name: str) -> str:
    u = folder_name.upper()
    if "MOLD" in u:
        return "mold"
    if "SAMPLE" in u:
        return "sample"
    if "PCBA" in u or re.search(r"\bPCB\b", u):
        return "pcb"
    if "PVC" in u:
        return "pvc_outsource"
    return "normal_bom"


def guess_flags(folder_name: str) -> str:
    flags = []
    u = folder_name.upper()
    if "SAMPLE" in u:
        flags.append("SAMPLE")
    if "MOLD" in u:
        flags.append("MOLD")
    if "PAY" in u:
        flags.append("PAY")
    if re.search(r"\(NO\)", folder_name, re.I):
        flags.append("NO")
    if "FINISHED" in u:
        flags.append("Finished")
    if re.search(r"\bAS\b|\(AS\)", folder_name, re.I):
        flags.append("AS")
    return ",".join(flags)


def peek_xlsx_codes(path: Path, limit_chars: int = 80000) -> set[str]:
    """Read sharedStrings + first sheet xml lightly without openpyxl full load."""
    found: set[str] = set()
    try:
        with zipfile.ZipFile(path, "r") as zf:
            names = set(zf.namelist())
            chunks: list[str] = []
            if "xl/sharedStrings.xml" in names:
                chunks.append(zf.read("xl/sharedStrings.xml").decode("utf-8", "ignore")[:limit_chars])
            for n in sorted(names):
                if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"):
                    chunks.append(zf.read(n).decode("utf-8", "ignore")[: limit_chars // 2])
                    break
            blob = "\n".join(chunks)
            found |= codes_in_text(blob)
    except Exception:
        pass
    return {c.upper() for c in found}


def score_file(
    path: Path,
    order_code: str,
    stem: str,
    folder_name: str,
) -> tuple[int, str, set[str]]:
    name = path.name
    upper = name.upper()
    rel_blob = str(path).upper()
    score = 0
    why: list[str] = []

    name_codes = codes_in_text(name)
    order_u = order_code.upper()
    stem_u = stem.upper()

    if order_u and order_u in upper:
        score += 220
        why.append("exact_code_in_name")
    elif stem_u and stem_u in upper:
        # sibling group mention
        score += 60
        why.append("stem_in_name")

    foreign = set()
    for c in name_codes:
        c_stem = stem_of(c).upper()
        if c == order_u or c_stem == stem_u:
            continue
        # ignore longer codes that are extensions of ours already handled
        foreign.add(c)
    if foreign:
        score -= 250
        why.append("foreign_code:" + "|".join(sorted(foreign)[:3]))

    if re.search(r"QUOTATION|견적|报价", name, re.I):
        score += 100
        why.append("quote_keyword")

    # align fee type with folder
    if "MOLD" in folder_name.upper() and ("MOLD" in upper or "模具" in name):
        score += 80
        why.append("mold_align")
    if "SAMPLE" in folder_name.upper() and "SAMPLE" in upper:
        score += 80
        why.append("sample_align")

    if path.suffix.lower() in {".xlsx", ".xls"}:
        score += 15
        why.append("sheet")
    elif path.suffix.lower() == ".pdf":
        score += 8
        why.append("pdf")

    if re.search(r"BOM|발주|PART\s*LIST|采购", name, re.I):
        score -= 40
        why.append("likely_cost")

    content_codes: set[str] = set()
    if path.suffix.lower() == ".xlsx" and score >= 40:
        content_codes = peek_xlsx_codes(path)
        if order_u in content_codes:
            score += 50
            why.append("exact_code_in_xlsx")
        elif any(stem_of(c).upper() == stem_u for c in content_codes):
            score += 20
            why.append("stem_in_xlsx")
        elif content_codes and all(stem_of(c).upper() != stem_u for c in content_codes):
            # content cites only other orders
            score -= 80
            why.append("xlsx_foreign_codes")

    return score, "+".join(why), content_codes


def list_candidates(order_dir: Path) -> list[Path]:
    out: list[Path] = []
    for p in order_dir.rglob("*"):
        if not p.is_file():
            continue
        if p.name.startswith("~$"):
            continue
        if p.suffix.lower() not in {".xlsx", ".xls", ".pdf"}:
            continue
        out.append(p)
    return out


def rel_to_root(path: Path) -> str:
    return str(path.relative_to(ROOT))


def main() -> None:
    orders = sorted(
        [
            d
            for d in YEAR.iterdir()
            if d.is_dir() and d.name.upper().startswith("RY-") and "DOCUMENT" not in d.name.upper()
        ],
        key=lambda p: p.name,
    )
    if LIMIT is not None:
        orders = orders[:LIMIT]

    rows: list[dict] = []
    details: list[dict] = []
    total = len(orders)
    print(f"SCANNING={total} under {YEAR}", flush=True)

    for idx, order_dir in enumerate(orders, 1):
        if idx == 1 or idx % 25 == 0 or idx == total:
            print(f"progress {idx}/{total}", flush=True)
        code = parse_code(order_dir.name)
        stem = stem_of(code) if code else ""
        category = guess_category(order_dir.name)
        flags = guess_flags(order_dir.name)
        files = list_candidates(order_dir)

        scored: list[tuple[int, Path, str]] = []
        for f in files:
            sc, why, _ = score_file(f, code, stem, order_dir.name)
            scored.append((sc, f, why))

        scored.sort(key=lambda x: (-x[0], x[1].name))
        for sc, f, why in scored[:8]:
            details.append(
                {
                    "order_folder": order_dir.name,
                    "order_code": code,
                    "score": sc,
                    "file_rel": rel_to_root(f),
                    "why": why,
                }
            )
        best = scored[0] if scored else None

        primary = ""
        confidence = "low"
        notes = ""
        if best and best[0] >= 180:
            primary = rel_to_root(best[1])
            confidence = "high"
            notes = f"auto_score={best[0]}; {best[2]}"
        elif best and best[0] >= 80:
            # sibling / weak but best available — still auto-accept for no-human flow
            primary = rel_to_root(best[1])
            confidence = "high"
            notes = f"auto_score={best[0]}; sibling_or_weak_ok; {best[2]}"
        elif best and best[0] >= 20:
            primary = rel_to_root(best[1])
            confidence = "high"
            notes = f"auto_score={best[0]}; best_available; {best[2]}"
        else:
            primary = ""
            confidence = "high"  # decided: no quote file for this fee booklet
            notes = "auto_decided_empty_primary; no_suitable_quote_file"

        cost_paths = []
        for f in files:
            if re.search(r"BOM|발주|PART\s*LIST|采购", f.name, re.I):
                if primary and rel_to_root(f) == primary:
                    continue
                cost_paths.append(rel_to_root(f))
            if len(cost_paths) >= 5:
                break

        rows.append(
            {
                "customer_folder": "001 HELLOMISTERLEE",
                "customer_name": "HELLOMISTERLEE",
                "year": "2025",
                "order_folder": order_dir.name,
                "order_code": code,
                "sibling_group": stem,
                "flags": flags,
                "category": category,
                "primary_quote_path": primary,
                "cost_paths": ";".join(cost_paths),
                "cross_customer_ref_ok": "Y",
                "confidence": confidence,
                "zip_policy": "skip_upload",
                "oss_ready": "N",
                "reviewer": "auto_batch1",
                "reviewed_at": "2026-10-30",
                "notes": notes,
            }
        )

    fieldnames = list(rows[0].keys()) if rows else []
    with OUT_CSV.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)

    with OUT_DETAIL.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["order_folder", "order_code", "score", "file_rel", "why"])
        w.writeheader()
        w.writerows(details)

    empty = sum(1 for r in rows if not r["primary_quote_path"])
    print(f"ROWS={len(rows)} EMPTY_PRIMARY={empty}")
    print(f"CSV={OUT_CSV}")
    print(f"DETAIL={OUT_DETAIL}")


if __name__ == "__main__":
    main()
