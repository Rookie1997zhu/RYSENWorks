# -*- coding: utf-8 -*-
"""Auto-clean order folders: primary quote + category from filenames (+ light xlsx peek)."""
from __future__ import annotations

import csv
import re
import shutil
import zipfile
from datetime import date
from pathlib import Path

ROOT = Path(r"E:\02 ORDER SHEET")
OUT_DIR = Path(__file__).resolve().parent
QUARANTINE = ROOT / "_LOCK_FILES_QUARANTINE"
TODAY = date.today().isoformat()

RY_RE = re.compile(r"(RY-[A-Z0-9]+(?:-[A-Z0-9]+)*)", re.I)
CODE_FROM_FOLDER = re.compile(r"^(RY-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*)")
STEM_RE = re.compile(r"^(RY-.+-\d{2,})([A-ZX])$", re.I)

BATCHES = [
    {
        "id": "batch1",
        "customer_folder": "001 HELLOMISTERLEE",
        "customer_name": "HELLOMISTERLEE",
        "years": ["2025"],
        "reviewer": "auto_batch1",
        "quarantine_locks": False,  # already done
    },
    {
        "id": "batch2",
        "customer_folder": "001 HELLOMISTERLEE",
        "customer_name": "HELLOMISTERLEE",
        "years": ["2017", "2018", "2019", "2020", "2021", "2022", "2023", "2024", "2026"],
        "reviewer": "auto_batch2",
        "quarantine_locks": True,
    },
    {
        "id": "batch3",
        "customer_folder": "002 SI LIGHTING",
        "customer_name": "SI LIGHTING",
        "years": ["2017", "2018", "2019", "2020", "2021", "2022", "2023", "2024", "2025", "2026"],
        "reviewer": "auto_batch3",
        "quarantine_locks": True,
    },
    {
        "id": "batch4",
        "reviewer": "auto_batch4",
        "output_csv": "batch4_other_customers.csv",
        "output_detail": "batch4_other_customers_candidates.csv",
        "customers": [
            {
                "customer_folder": "000 CONNECTED",
                "customer_name": "CONNECTED",
                "years": ["2024", "2025", "2026"],
                "layout": "years",
                "skip_dirs": [],
                "quarantine_locks": True,
            },
            {
                "customer_folder": "003 UNION(최실용)",
                "customer_name": "UNION",
                "years": ["2025", "2026"],
                "layout": "years",
                "skip_dirs": ["00 DOCUMENTS", "01 사업관련", "99 업체분석"],
                "quarantine_locks": True,
            },
            {
                "customer_folder": "004 DAONSYS",
                "customer_name": "DAONSYS",
                "years": ["2018", "2019", "2020", "2021", "2022", "2023", "2024", "2025", "2026"],
                "layout": "years",
                "skip_dirs": [],
                "quarantine_locks": True,
            },
            {
                "customer_folder": "005 DAONSYS(중국 소주)",
                "customer_name": "DAONSYS(중국 소주)",
                "years": ["2025"],
                "layout": "years",
                "skip_dirs": [],
                "quarantine_locks": True,
            },
            {
                "customer_folder": "006 DDREAM",
                "customer_name": "DDREAM",
                "years": [],
                "layout": "flat",
                "skip_dirs": ["00 두드림 정리"],
                "quarantine_locks": True,
            },
            {
                "customer_folder": "007 SSWEDO",
                "customer_name": "SSWEDO",
                "years": ["2026"],
                "layout": "years",
                "skip_dirs": ["DOCUMENTS"],
                "quarantine_locks": True,
            },
        ],
    },
]


def parse_code(folder_name: str) -> str:
    m = CODE_FROM_FOLDER.match(folder_name)
    return m.group(1) if m else ""


def stem_of(code: str) -> str:
    m = STEM_RE.match(code)
    if m:
        return m.group(1)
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
            found |= codes_in_text("\n".join(chunks))
    except Exception:
        pass
    return {c.upper() for c in found}


def score_file(path: Path, order_code: str, stem: str, folder_name: str) -> tuple[int, str]:
    name = path.name
    upper = name.upper()
    score = 0
    why: list[str] = []
    name_codes = codes_in_text(name)
    order_u = order_code.upper()
    stem_u = stem.upper()

    if order_u and order_u in upper:
        score += 220
        why.append("exact_code_in_name")
    elif stem_u and stem_u in upper:
        score += 60
        why.append("stem_in_name")

    foreign = []
    for c in name_codes:
        c_stem = stem_of(c).upper()
        if c == order_u or c_stem == stem_u:
            continue
        foreign.append(c)
    if foreign:
        score -= 250
        why.append("foreign_code:" + "|".join(sorted(foreign)[:3]))

    if re.search(r"QUOTATION|견적|报价", name, re.I):
        score += 100
        why.append("quote_keyword")

    fu = folder_name.upper()
    if "MOLD" in fu and ("MOLD" in upper or "模具" in name):
        score += 80
        why.append("mold_align")
    if "SAMPLE" in fu and "SAMPLE" in upper:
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

    if path.suffix.lower() == ".xlsx" and score >= 40:
        content_codes = peek_xlsx_codes(path)
        if order_u in content_codes:
            score += 50
            why.append("exact_code_in_xlsx")
        elif any(stem_of(c).upper() == stem_u for c in content_codes):
            score += 20
            why.append("stem_in_xlsx")
        elif content_codes and all(stem_of(c).upper() != stem_u for c in content_codes):
            score -= 80
            why.append("xlsx_foreign_codes")

    return score, "+".join(why)


def list_candidates(order_dir: Path) -> list[Path]:
    out: list[Path] = []
    for p in order_dir.rglob("*"):
        if not p.is_file() or p.name.startswith("~$"):
            continue
        if p.suffix.lower() in {".xlsx", ".xls", ".pdf"}:
            out.append(p)
    return out


def rel_to_root(path: Path) -> str:
    return str(path.relative_to(ROOT))


def quarantine_locks(year_dir: Path, customer_folder: str, year: str) -> int:
    moved = 0
    q_base = QUARANTINE / customer_folder / year
    for p in year_dir.rglob("~$*"):
        if not p.is_file():
            continue
        try:
            rel = p.relative_to(year_dir)
        except ValueError:
            continue
        dest = q_base / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            i = 1
            while True:
                cand = dest.with_name(f"{p.stem}__{i}{p.suffix}")
                if not cand.exists():
                    dest = cand
                    break
                i += 1
        try:
            shutil.move(str(p), str(dest))
            moved += 1
        except Exception as e:
            print(f"LOCK_FAIL {p}: {e}", flush=True)
    return moved


def iter_order_dirs(parent_dir: Path, skip_names: set[str] | None = None):
    if not parent_dir.is_dir():
        return
    skip_u = {s.upper() for s in (skip_names or set())}
    for d in sorted(parent_dir.iterdir(), key=lambda p: p.name):
        if not d.is_dir():
            continue
        if d.name.upper() in skip_u:
            continue
        name_u = d.name.upper()
        if not name_u.startswith("RY-"):
            continue
        # year-level document packs, e.g. RY-DL-HM-25-000 DOCUMENT
        if re.search(r"-0+\s+DOCUMENT", name_u) or re.search(r"-0+\s+DOCUMENTS?\b", name_u):
            continue
        if re.match(r"^RY-.+-00\s+DOCUMENT", name_u):
            continue
        yield d


def year_from_code(code: str) -> str:
    m = re.search(r"-(\d{2})-", code)
    if m:
        yy = int(m.group(1))
        return f"20{yy:02d}" if yy <= 99 else "unknown"
    return "unknown"


def score_order(
    order_dir: Path,
    year: str,
    customer_folder: str,
    customer_name: str,
    reviewer: str,
) -> tuple[dict, list[dict]]:
    code = parse_code(order_dir.name)
    stem = stem_of(code) if code else ""
    category = guess_category(order_dir.name)
    flags = guess_flags(order_dir.name)
    files = list_candidates(order_dir)

    scored: list[tuple[int, Path, str]] = []
    for f in files:
        sc, why = score_file(f, code, stem, order_dir.name)
        scored.append((sc, f, why))
    scored.sort(key=lambda x: (-x[0], x[1].name))

    details: list[dict] = []
    for sc, f, why in scored[:8]:
        details.append(
            {
                "customer_folder": customer_folder,
                "year": year,
                "order_folder": order_dir.name,
                "order_code": code,
                "score": sc,
                "file_rel": rel_to_root(f),
                "why": why,
            }
        )

    best = scored[0] if scored else None
    if best and best[0] >= 180:
        primary = rel_to_root(best[1])
        notes = f"auto_score={best[0]}; {best[2]}"
    elif best and best[0] >= 80:
        primary = rel_to_root(best[1])
        notes = f"auto_score={best[0]}; sibling_or_weak_ok; {best[2]}"
    elif best and best[0] >= 20:
        primary = rel_to_root(best[1])
        notes = f"auto_score={best[0]}; best_available; {best[2]}"
    else:
        primary = ""
        notes = "auto_decided_empty_primary; no_suitable_quote_file"

    cost_paths = []
    for f in files:
        if re.search(r"BOM|발주|PART\s*LIST|采购", f.name, re.I):
            if primary and rel_to_root(f) == primary:
                continue
            cost_paths.append(rel_to_root(f))
        if len(cost_paths) >= 5:
            break

    row = {
        "customer_folder": customer_folder,
        "customer_name": customer_name,
        "year": year,
        "order_folder": order_dir.name,
        "order_code": code,
        "sibling_group": stem,
        "flags": flags,
        "category": category,
        "primary_quote_path": primary,
        "cost_paths": ";".join(cost_paths),
        "cross_customer_ref_ok": "Y",
        "confidence": "high",
        "zip_policy": "skip_upload",
        "oss_ready": "N",
        "reviewer": reviewer,
        "reviewed_at": TODAY,
        "notes": notes,
    }
    return row, details


def collect_customer_orders(cust: dict) -> tuple[list[tuple[str, Path]], int]:
    """Return (year, order_dir) list and locks moved."""
    customer_folder = cust["customer_folder"]
    customer_root = ROOT / customer_folder
    skip = set(cust.get("skip_dirs") or [])
    locks_moved = 0
    order_dirs: list[tuple[str, Path]] = []

    if not customer_root.is_dir():
        print(f"MISSING_CUSTOMER {customer_folder}", flush=True)
        return order_dirs, 0

    layout = cust.get("layout", "years")
    if layout == "flat":
        if cust.get("quarantine_locks"):
            n = quarantine_locks(customer_root, customer_folder, "flat")
            locks_moved += n
            print(f"LOCKS {customer_folder}/flat moved={n}", flush=True)
        for d in iter_order_dirs(customer_root, skip):
            code = parse_code(d.name)
            year = year_from_code(code) if code else "unknown"
            order_dirs.append((year, d))
        return order_dirs, locks_moved

    year_list: list[str] = []
    for y in cust.get("years") or []:
        if y in skip:
            continue
        yd = customer_root / y
        if yd.is_dir():
            year_list.append(y)
        else:
            print(f"SKIP_MISSING_YEAR {customer_folder}/{y}", flush=True)

    if cust.get("quarantine_locks"):
        for y in year_list:
            n = quarantine_locks(customer_root / y, customer_folder, y)
            locks_moved += n
            print(f"LOCKS {customer_folder}/{y} moved={n}", flush=True)

    for y in year_list:
        for d in iter_order_dirs(customer_root / y, skip):
            order_dirs.append((y, d))
    return order_dirs, locks_moved


FIELDNAMES = [
    "customer_folder",
    "customer_name",
    "year",
    "order_folder",
    "order_code",
    "sibling_group",
    "flags",
    "category",
    "primary_quote_path",
    "cost_paths",
    "cross_customer_ref_ok",
    "confidence",
    "zip_policy",
    "oss_ready",
    "reviewer",
    "reviewed_at",
    "notes",
]


def write_outputs(
    batch_id: str,
    customer_name: str,
    rows: list[dict],
    details: list[dict],
    locks_moved: int,
    out_csv: Path | None = None,
    out_detail: Path | None = None,
) -> dict:
    from collections import Counter

    if out_csv is None:
        if batch_id == "batch1":
            out_csv = OUT_DIR / "batch1_hellomisterlee_2025.csv"
            out_detail = OUT_DIR / "batch1_hellomisterlee_2025_candidates.csv"
        elif batch_id == "batch2":
            out_csv = OUT_DIR / "batch2_hellomisterlee_other_years.csv"
            out_detail = OUT_DIR / "batch2_hellomisterlee_other_years_candidates.csv"
        elif batch_id == "batch3":
            out_csv = OUT_DIR / "batch3_si_lighting.csv"
            out_detail = OUT_DIR / "batch3_si_lighting_candidates.csv"
        else:
            safe = customer_name.lower().replace(" ", "_")
            out_csv = OUT_DIR / f"{batch_id}_{safe}.csv"
            out_detail = OUT_DIR / f"{batch_id}_{safe}_candidates.csv"

    assert out_detail is not None
    fieldnames = list(rows[0].keys()) if rows else FIELDNAMES
    with out_csv.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)

    detail_fields = ["customer_folder", "year", "order_folder", "order_code", "score", "file_rel", "why"]
    # batch1-3 details historically lacked customer_folder
    if details and "customer_folder" not in details[0]:
        detail_fields = ["year", "order_folder", "order_code", "score", "file_rel", "why"]
    with out_detail.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=detail_fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(details)

    empty = sum(1 for r in rows if not r["primary_quote_path"])
    cats = Counter(r["category"] for r in rows)
    by_customer = Counter(r["customer_folder"] for r in rows)
    summary = {
        "id": batch_id,
        "rows": len(rows),
        "empty_primary": empty,
        "locks_moved": locks_moved,
        "cats": dict(cats),
        "by_customer": dict(by_customer),
        "csv": str(out_csv),
    }
    print(
        f"DONE {batch_id} ROWS={len(rows)} EMPTY={empty} LOCKS={locks_moved} "
        f"CATS={dict(cats)} BY_CUSTOMER={dict(by_customer)}",
        flush=True,
    )
    print(f"CSV={out_csv}", flush=True)
    return summary


def process_batch(batch: dict) -> dict:
    reviewer = batch["reviewer"]
    batch_id = batch["id"]

    # Multi-customer batch (batch4)
    if "customers" in batch:
        rows: list[dict] = []
        details: list[dict] = []
        locks_moved = 0
        print(f"BATCH={batch_id} multi-customer", flush=True)
        for cust in batch["customers"]:
            order_dirs, nlocks = collect_customer_orders(cust)
            locks_moved += nlocks
            print(
                f"  customer={cust['customer_folder']} orders={len(order_dirs)}",
                flush=True,
            )
            for idx, (year, order_dir) in enumerate(order_dirs, 1):
                if idx == 1 or idx % 50 == 0 or idx == len(order_dirs):
                    print(
                        f"    progress {cust['customer_folder']} {idx}/{len(order_dirs)}",
                        flush=True,
                    )
                row, det = score_order(
                    order_dir,
                    year,
                    cust["customer_folder"],
                    cust["customer_name"],
                    reviewer,
                )
                rows.append(row)
                details.extend(det)
        return write_outputs(
            batch_id,
            "other_customers",
            rows,
            details,
            locks_moved,
            out_csv=OUT_DIR / batch["output_csv"],
            out_detail=OUT_DIR / batch["output_detail"],
        )

    # Single-customer batches (1–3)
    customer_folder = batch["customer_folder"]
    customer_name = batch["customer_name"]
    cust = {
        "customer_folder": customer_folder,
        "customer_name": customer_name,
        "years": batch.get("years") or [],
        "layout": batch.get("layout", "years"),
        "skip_dirs": batch.get("skip_dirs") or [],
        "quarantine_locks": batch.get("quarantine_locks", False),
    }
    order_dirs, locks_moved = collect_customer_orders(cust)
    total = len(order_dirs)
    print(f"BATCH={batch_id} ORDERS={total}", flush=True)

    rows = []
    details = []
    for idx, (year, order_dir) in enumerate(order_dirs, 1):
        if idx == 1 or idx % 50 == 0 or idx == total:
            print(f"  progress {idx}/{total}", flush=True)
        row, det = score_order(order_dir, year, customer_folder, customer_name, reviewer)
        # strip customer_folder from detail for backward-compatible candidate files
        for d in det:
            d.pop("customer_folder", None)
        rows.append(row)
        details.extend(det)

    return write_outputs(batch_id, customer_name, rows, details, locks_moved)


def main(only: list[str] | None = None) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    summaries = []
    for batch in BATCHES:
        if only and batch["id"] not in only:
            continue
        summaries.append(process_batch(batch))
    print("ALL_DONE", summaries, flush=True)


if __name__ == "__main__":
    import sys

    only = [a for a in sys.argv[1:] if a.startswith("batch")]
    main(only or ["batch4"])
