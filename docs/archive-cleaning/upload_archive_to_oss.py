# -*- coding: utf-8 -*-
"""用官方 ossutil 将 E:\\clean data\\orders 同步到 rysenworks-erp-media/archive/。

不修改源盘；不使用 --delete。密钥从 .env.production 或进程环境变量读取，不写入本仓库。
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
# 整理副本曾在 E:\clean data，现以 D:\clean data 为准；ossutil 可仍放在 E: 工具目录。
CLEAN_ROOT = Path(r"D:\clean data")
ORDERS_DIR = CLEAN_ROOT / "orders"
INDEX_DIR = CLEAN_ROOT / "index"
MANIFEST_PATH = INDEX_DIR / "oss_upload_manifest.csv"
LOG_PATH = CLEAN_ROOT / "oss_upload_log.txt"
CHECKPOINT_DIR = CLEAN_ROOT / "tools" / "ossutil-checkpoint"
OSSUTIL_CANDIDATES = [
    CLEAN_ROOT / "tools" / "ossutil" / "ossutil-2.4.1-windows-amd64" / "ossutil.exe",
    Path(r"E:\clean data\tools\ossutil\ossutil-2.4.1-windows-amd64\ossutil.exe"),
]
ENV_PRODUCTION = REPO_ROOT / ".env.production"

DEFAULT_BUCKET = "rysenworks-erp-media"
DEFAULT_ENDPOINT = "oss-cn-hongkong.aliyuncs.com"
DEFAULT_REGION = "cn-hongkong"
PREFIX = "archive"
BATCH_CSVS = [
    Path(__file__).resolve().parent / "batch1_hellomisterlee_2025.csv",
    Path(__file__).resolve().parent / "batch2_hellomisterlee_other_years.csv",
    Path(__file__).resolve().parent / "batch3_si_lighting.csv",
    Path(__file__).resolve().parent / "batch4_other_customers.csv",
]

MANIFEST_FIELDS = [
    "original_path",
    "oss_key",
    "sha256",
    "size",
    "status",
    "updated_at",
    "notes",
]


def log(msg: str) -> None:
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_dotenv(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        out[key.strip()] = val.strip().strip('"').strip("'")
    return out


def ensure_oss_env() -> tuple[str, str, str]:
    """返回 (bucket, endpoint, region)；确保 AK/SK 在环境变量中。"""
    file_env = load_dotenv(ENV_PRODUCTION)
    for key in ("OSS_ACCESS_KEY_ID", "OSS_ACCESS_KEY_SECRET", "OSS_BUCKET", "OSS_ENDPOINT", "OSS_REGION"):
        if not os.environ.get(key) and file_env.get(key):
            os.environ[key] = file_env[key]
    ak = os.environ.get("OSS_ACCESS_KEY_ID", "").strip()
    sk = os.environ.get("OSS_ACCESS_KEY_SECRET", "").strip()
    if not ak or not sk:
        raise SystemExit("缺少 OSS_ACCESS_KEY_ID / OSS_ACCESS_KEY_SECRET（请检查 .env.production 或环境变量）")
    bucket = os.environ.get("OSS_BUCKET", "").strip() or DEFAULT_BUCKET
    endpoint = os.environ.get("OSS_ENDPOINT", "").strip() or DEFAULT_ENDPOINT
    region = os.environ.get("OSS_REGION", "").strip() or DEFAULT_REGION
    os.environ["OSS_BUCKET"] = bucket
    os.environ["OSS_ENDPOINT"] = endpoint
    os.environ["OSS_REGION"] = region
    return bucket, endpoint, region


def sha256_file(path: Path, chunk: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            buf = f.read(chunk)
            if not buf:
                break
            h.update(buf)
    return h.hexdigest()


def iter_order_files(limit: int | None = None):
    n = 0
    for fp in ORDERS_DIR.rglob("*"):
        if not fp.is_file():
            continue
        yield fp
        n += 1
        if limit is not None and n >= limit:
            return


def rel_to_oss_key(fp: Path) -> str:
    rel = fp.relative_to(ORDERS_DIR).as_posix()
    return f"{PREFIX}/{rel}"


def load_manifest() -> dict[str, dict]:
    if not MANIFEST_PATH.is_file():
        return {}
    rows: dict[str, dict] = {}
    with MANIFEST_PATH.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            key = (row.get("original_path") or "").strip()
            if key:
                rows[key] = row
    return rows


def write_manifest(rows: dict[str, dict]) -> None:
    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    with MANIFEST_PATH.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS)
        w.writeheader()
        for key in sorted(rows):
            row = rows[key]
            w.writerow({k: row.get(k, "") for k in MANIFEST_FIELDS})


def build_or_update_manifest(limit: int | None, skip_hash: bool) -> dict[str, dict]:
    rows = load_manifest()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for fp in iter_order_files(limit=limit):
        original = str(fp)
        oss_key = rel_to_oss_key(fp)
        size = fp.stat().st_size
        prev = rows.get(original, {})
        digest = prev.get("sha256") or ""
        if not skip_hash and (not digest or str(prev.get("size")) != str(size)):
            digest = sha256_file(fp)
        status = prev.get("status") or "pending"
        if status not in ("uploaded", "pending", "failed"):
            status = "pending"
        if status == "uploaded" and str(prev.get("size")) == str(size) and prev.get("oss_key") == oss_key:
            continue
        if status == "uploaded" and str(prev.get("size")) != str(size):
            status = "pending"
        rows[original] = {
            "original_path": original,
            "oss_key": oss_key,
            "sha256": digest,
            "size": str(size),
            "status": status if status == "uploaded" else "pending",
            "updated_at": now,
            "notes": prev.get("notes", ""),
        }
    write_manifest(rows)
    return rows


def find_ossutil() -> Path:
    for candidate in OSSUTIL_CANDIDATES:
        if candidate.is_file():
            return candidate
    raise SystemExit(
        "找不到 ossutil.exe。请将官方 Windows amd64 包解压到 "
        + " 或 ".join(str(p) for p in OSSUTIL_CANDIDATES)
    )


def run_ossutil_sync(
    *,
    bucket: str,
    endpoint: str,
    region: str,
    dry_run: bool,
    limit: int | None,
    ignore_existing: bool,
    sync_src: Path | None = None,
) -> int:
    exe = find_ossutil()
    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
    dest = f"oss://{bucket}/{PREFIX}/"
    src = sync_src or ORDERS_DIR
    cmd = [
        str(exe),
        "sync",
        str(src),
        dest,
        "-e",
        endpoint,
        "--region",
        region,
        "--checkpoint-dir",
        str(CHECKPOINT_DIR),
        "--bigfile-threshold",
        "20Mi",
        "--part-size",
        "8Mi",
        "-j",
        "2",
        "--parallel",
        "4",
        "--connect-timeout",
        "60",
        "--read-timeout",
        "120",
        "--retry-times",
        "20",
        # 单文件上限；大设计稿易拖死 sync
        "--max-size",
        "15Mi",
        "-f",
    ]
    if dry_run:
        cmd.append("-n")
    if ignore_existing:
        cmd.append("--ignore-existing")
    # 第一优先级：报价/成本表。规则按顺序匹配，最后 exclude * 丢掉其余
    for pattern in ("*.xlsx", "*.xls", "*.xlsm", "*.csv"):
        cmd.extend(["--include", pattern])
    cmd.extend(["--exclude", "*"])
    # 严禁 --delete
    _ = limit
    log("RUN " + " ".join(cmd[:6] + ["<creds via env>"] + cmd[6:]))
    proc = subprocess.run(cmd, check=False)
    return proc.returncode


def mark_manifest_after_sync(rows: dict[str, dict], limit: int | None, ok: bool) -> None:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    touched = 0
    for fp in iter_order_files(limit=limit):
        original = str(fp)
        row = rows.get(original)
        if not row:
            continue
        if ok:
            row["status"] = "uploaded"
            row["notes"] = (row.get("notes") or "").replace("sync_failed", "").strip()
        else:
            if row.get("status") != "uploaded":
                row["status"] = "failed"
                row["notes"] = "sync_failed"
        row["updated_at"] = now
        rows[original] = row
        touched += 1
    write_manifest(rows)
    log(f"manifest updated touched={touched} ok={ok}")


def order_folder_key(customer: str, year: str, order_folder: str) -> str:
    if year and year != "unknown":
        return str(ORDERS_DIR / customer / year / order_folder)
    return str(ORDERS_DIR / customer / order_folder)


def backfill_oss_ready(rows: dict[str, dict]) -> None:
    """订单夹下所有已登记文件均为 uploaded 时，将该行 oss_ready 设为 Y。"""
    uploaded_dirs: set[str] = set()
    pending_dirs: set[str] = set()
    for original, row in rows.items():
        p = Path(original)
        try:
            rel = p.relative_to(ORDERS_DIR)
        except ValueError:
            continue
        # customer/year/order/... or customer/order/...
        parts = rel.parts
        if len(parts) < 2:
            continue
        # 取订单根：前 3 段（有年）或前 2 段（flat）
        if len(parts) >= 3 and parts[1].isdigit() and len(parts[1]) == 4:
            order_root = str(ORDERS_DIR / parts[0] / parts[1] / parts[2])
        else:
            order_root = str(ORDERS_DIR / parts[0] / parts[1])
        if row.get("status") == "uploaded":
            uploaded_dirs.add(order_root)
        else:
            pending_dirs.add(order_root)

    complete = {d for d in uploaded_dirs if d not in pending_dirs}
    log(f"oss_ready candidates order_dirs={len(complete)}")

    for csv_path in BATCH_CSVS:
        if not csv_path.is_file():
            continue
        with csv_path.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            fieldnames = list(reader.fieldnames or [])
            data = list(reader)
        changed = 0
        for row in data:
            customer = (row.get("customer_folder") or "").strip()
            year = (row.get("year") or "").strip()
            order_folder = (row.get("order_folder") or "").strip()
            # flat 回退
            year_path = ORDERS_DIR / customer / year / order_folder
            flat_path = ORDERS_DIR / customer / order_folder
            root = None
            if year and year != "unknown" and year_path.is_dir():
                root = str(year_path)
            elif flat_path.is_dir():
                root = str(flat_path)
            elif year and year != "unknown":
                root = str(year_path)
            else:
                root = str(flat_path)
            if root in complete and row.get("oss_ready") != "Y":
                row["oss_ready"] = "Y"
                changed += 1
        with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(data)
        # 同步到 clean data index
        dest = INDEX_DIR / csv_path.name
        dest.write_bytes(csv_path.read_bytes())
        log(f"backfill {csv_path.name} oss_ready_set={changed}")


def main() -> None:
    parser = argparse.ArgumentParser(description="ossutil sync orders -> oss://bucket/archive/")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="试点：只同步前 N 个文件（临时子集目录；勿用 max-sync-num）",
    )
    parser.add_argument("--skip-hash", action="store_true", help="不计算 sha256（加速清单）")
    parser.add_argument("--ignore-existing", action="store_true", help="跳过目标已存在对象")
    parser.add_argument("--retry-failed", action="store_true", help="不跳过已存在，便于重传失败项")
    parser.add_argument("--manifest-only", action="store_true", help="只重建清单，不上传")
    parser.add_argument("--backfill-only", action="store_true", help="只根据现有清单回写 oss_ready")
    args = parser.parse_args()

    if not ORDERS_DIR.is_dir():
        raise SystemExit(f"缺少 orders 目录：{ORDERS_DIR}")

    if args.backfill_only:
        rows = load_manifest()
        backfill_oss_ready(rows)
        return

    log("=== upload_archive_to_oss (ossutil) start ===")
    rows = build_or_update_manifest(limit=args.limit, skip_hash=args.skip_hash)
    pending = sum(1 for r in rows.values() if r.get("status") != "uploaded")
    log(f"manifest rows={len(rows)} pending_or_other={pending} path={MANIFEST_PATH}")

    if args.manifest_only:
        log("manifest-only done")
        return

    bucket, endpoint, region = ensure_oss_env()
    log(f"bucket={bucket} endpoint={endpoint} region={region} prefix={PREFIX}/")

    ignore_existing = args.ignore_existing and not args.retry_failed
    # 试点：硬链/复制前 N 个文件到临时目录再 sync，避免 max-sync-num 语义不符
    sync_src = ORDERS_DIR
    pilot_dir = None
    if args.limit is not None:
        pilot_dir = CLEAN_ROOT / "tools" / f"pilot_orders_{args.limit}"
        if pilot_dir.exists():
            import shutil

            shutil.rmtree(pilot_dir, ignore_errors=True)
        for fp in iter_order_files(limit=args.limit):
            rel = fp.relative_to(ORDERS_DIR)
            dest = pilot_dir / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.link(fp, dest)
            except OSError:
                import shutil

                shutil.copy2(fp, dest)
        sync_src = pilot_dir
        log(f"pilot src={pilot_dir} files={args.limit}")

    code = run_ossutil_sync(
        bucket=bucket,
        endpoint=endpoint,
        region=region,
        dry_run=args.dry_run,
        limit=None,
        ignore_existing=ignore_existing,
        sync_src=sync_src,
    )
    ok = code == 0 and not args.dry_run
    if args.dry_run:
        log(f"dry-run finished exit={code}")
    else:
        mark_manifest_after_sync(rows, limit=args.limit, ok=ok)
        if ok and args.limit is None:
            backfill_oss_ready(load_manifest())
        elif ok and args.limit is not None:
            log("skip oss_ready backfill because --limit is set (partial upload)")
        else:
            log(f"sync failed exit={code}; scoped files marked failed")
            raise SystemExit(code)
    log("=== upload_archive_to_oss done ===")


if __name__ == "__main__":
    main()
