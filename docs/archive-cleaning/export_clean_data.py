# -*- coding: utf-8 -*-
"""按 Batch-1～4 总表从 E:\\02 ORDER SHEET 复制订单资料到 E:\\clean data（不改源文件），再按批打包。"""
from __future__ import annotations

import csv
import os
import shutil
import sys
import zipfile
from datetime import datetime
from pathlib import Path

SRC_ROOT = Path(r"E:\02 ORDER SHEET")
DST_ROOT = Path(r"E:\clean data")
ORDERS_DIR = DST_ROOT / "orders"
INDEX_DIR = DST_ROOT / "index"
PACKAGES_DIR = DST_ROOT / "packages"
LOG_PATH = DST_ROOT / "export_log.txt"

REPO_CLEAN = Path(__file__).resolve().parent
BATCH_CSVS = [
    ("batch1", REPO_CLEAN / "batch1_hellomisterlee_2025.csv"),
    ("batch2", REPO_CLEAN / "batch2_hellomisterlee_other_years.csv"),
    ("batch3", REPO_CLEAN / "batch3_si_lighting.csv"),
    ("batch4", REPO_CLEAN / "batch4_other_customers.csv"),
]

SKIP_NAME_PREFIXES = ("~$",)
SKIP_SUFFIXES = {".zip"}  # 与 zip_policy=skip_upload 一致：冗余大包不复制


def win_long(path: Path) -> str:
    """Windows 长路径前缀，避免 MAX_PATH(260) 导致 CopyFile 失败。"""
    s = str(path)
    if s.startswith("\\\\?\\"):
        return s
    # 需要绝对路径
    try:
        s = str(path.resolve())
    except OSError:
        s = str(path.absolute())
    if s.startswith("\\\\"):
        return "\\\\?\\UNC\\" + s.lstrip("\\")
    return "\\\\?\\" + s


def ensure_dir(path: Path) -> None:
    os.makedirs(win_long(path), exist_ok=True)


def log(msg: str) -> None:
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def should_skip_file(path: Path) -> bool:
    name = path.name
    if any(name.startswith(p) for p in SKIP_NAME_PREFIXES):
        return True
    if path.suffix.lower() in SKIP_SUFFIXES:
        return True
    return False


def resolve_order_dirs(row: dict) -> tuple[Path, Path]:
    """返回 (源目录, 目标目录)。优先年份层；不存在则回退 flat（如 DDREAM）。"""
    customer = (row.get("customer_folder") or "").strip()
    year = (row.get("year") or "").strip()
    order_folder = (row.get("order_folder") or "").strip()
    flat_src = SRC_ROOT / customer / order_folder
    flat_dst = ORDERS_DIR / customer / order_folder
    if year and year != "unknown":
        year_src = SRC_ROOT / customer / year / order_folder
        year_dst = ORDERS_DIR / customer / year / order_folder
        if year_src.is_dir():
            return year_src, year_dst
        if flat_src.is_dir():
            return flat_src, flat_dst
        return year_src, year_dst
    return flat_src, flat_dst


def copy_tree_filtered(src: Path, dst: Path) -> tuple[int, int, int]:
    """返回 (files_copied, bytes_copied, files_skipped)."""
    copied = 0
    skipped = 0
    nbytes = 0
    if not src.is_dir():
        return 0, 0, 0
    for fp in src.rglob("*"):
        if not fp.is_file():
            continue
        if should_skip_file(fp):
            skipped += 1
            continue
        rel = fp.relative_to(src)
        out = dst / rel
        ensure_dir(out.parent)
        src_s = win_long(fp)
        dst_s = win_long(out)
        try:
            src_size = os.path.getsize(src_s)
            if os.path.exists(dst_s) and os.path.getsize(dst_s) == src_size:
                continue
        except OSError:
            src_size = None
        try:
            shutil.copy2(src_s, dst_s)
        except OSError as exc:
            # 个别超深/损坏路径记日志后跳过，不中断整批
            log(f"COPY_FAIL {fp} -> {out}: {exc}")
            skipped += 1
            continue
        copied += 1
        if src_size is not None:
            nbytes += src_size
        else:
            try:
                nbytes += os.path.getsize(src_s)
            except OSError:
                pass
    return copied, nbytes, skipped


def load_rows(csv_path: Path) -> list[dict]:
    with csv_path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def export_batch(batch_id: str, csv_path: Path) -> dict:
    rows = load_rows(csv_path)
    stats = {
        "batch": batch_id,
        "rows": len(rows),
        "copied_orders": 0,
        "missing_orders": 0,
        "files": 0,
        "bytes": 0,
        "skipped_files": 0,
        "empty_primary": 0,
    }
    for row in rows:
        if not (row.get("primary_quote_path") or "").strip():
            stats["empty_primary"] += 1
        src, dst = resolve_order_dirs(row)
        if not src.is_dir():
            stats["missing_orders"] += 1
            log(f"[{batch_id}] MISSING {src}")
            continue
        c, b, s = copy_tree_filtered(src, dst)
        stats["copied_orders"] += 1
        stats["files"] += c
        stats["bytes"] += b
        stats["skipped_files"] += s
    return stats


def write_manifest(all_stats: list[dict]) -> Path:
    path = INDEX_DIR / "export_manifest.csv"
    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    fields = [
        "batch",
        "rows",
        "copied_orders",
        "missing_orders",
        "files",
        "bytes",
        "skipped_files",
        "empty_primary",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for s in all_stats:
            w.writerow(s)
    return path


def zip_batch(batch_id: str) -> Path | None:
    """把该批在 orders 下涉及的客户目录打进 packages。"""
    csv_path = dict(BATCH_CSVS)[batch_id]
    rows = load_rows(csv_path)
    rel_roots: set[Path] = set()
    for row in rows:
        _src, dst = resolve_order_dirs(row)
        try:
            rel_roots.add(dst.relative_to(ORDERS_DIR))
        except ValueError:
            continue

    PACKAGES_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = PACKAGES_DIR / f"{batch_id}_orders.zip"
    if zip_path.exists():
        zip_path.unlink()

    count = 0
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as zf:
        for rel in sorted(rel_roots):
            src = ORDERS_DIR / rel
            if not src.exists():
                continue
            if src.is_file():
                zf.write(src, arcname=str(Path("orders") / rel).replace("\\", "/"))
                count += 1
                continue
            for fp in src.rglob("*"):
                if fp.is_file():
                    arc = Path("orders") / fp.relative_to(ORDERS_DIR)
                    zf.write(win_long(fp), arcname=str(arc).replace("\\", "/"))
                    count += 1
        # 附带该批总表
        index_name = csv_path.name
        index_src = INDEX_DIR / index_name
        if index_src.is_file():
            zf.write(index_src, arcname=f"index/{index_name}")
    log(f"[{batch_id}] zip files={count} -> {zip_path} ({zip_path.stat().st_size / 1024 / 1024:.1f} MB)")
    return zip_path


def main(only_batches: list[str] | None = None) -> None:
    DST_ROOT.mkdir(parents=True, exist_ok=True)
    ORDERS_DIR.mkdir(parents=True, exist_ok=True)
    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    PACKAGES_DIR.mkdir(parents=True, exist_ok=True)

    selected = [(b, p) for b, p in BATCH_CSVS if not only_batches or b in only_batches]
    if not selected:
        raise SystemExit(f"no batches matched: {only_batches}")

    log("=== export_clean_data start ===")
    log(f"src={SRC_ROOT}")
    log(f"dst={DST_ROOT}")
    log(f"batches={[b for b, _ in selected]}")
    log("policy: copy order folders from Batch CSV; skip ~$* and .zip; never modify source")

    # 复制总表到 index
    for batch_id, csv_path in selected:
        shutil.copy2(csv_path, INDEX_DIR / csv_path.name)
        cand = csv_path.with_name(csv_path.stem + "_candidates.csv")
        if cand.is_file():
            shutil.copy2(cand, INDEX_DIR / cand.name)

    all_stats: list[dict] = []
    for batch_id, csv_path in selected:
        log(f"--- copy {batch_id} ---")
        st = export_batch(batch_id, csv_path)
        all_stats.append(st)
        log(
            f"[{batch_id}] rows={st['rows']} orders={st['copied_orders']} "
            f"missing={st['missing_orders']} files={st['files']} "
            f"GB={st['bytes'] / 1024 / 1024 / 1024:.2f} skipped={st['skipped_files']} "
            f"empty_primary={st['empty_primary']}"
        )

    manifest = write_manifest(all_stats)
    log(f"manifest={manifest}")

    log("--- packaging ---")
    for batch_id, _ in selected:
        zip_batch(batch_id)

    # 总索引包（仅 CSV，体积小）
    index_zip = PACKAGES_DIR / "index_all.csv.zip"
    with zipfile.ZipFile(index_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in INDEX_DIR.glob("*"):
            if p.is_file():
                zf.write(p, arcname=p.name)
    log(f"index zip -> {index_zip}")
    log("=== export_clean_data done ===")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a.startswith("batch")]
    main(only_batches=args or None)
