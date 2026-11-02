# -*- coding: utf-8 -*-
"""补传尚未进入 OSS archive/ 的文件：逐个 ossutil cp，超时则跳过继续。"""
from __future__ import annotations

import csv
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CLEAN_ROOT = Path(r"D:\clean data")
ORDERS_DIR = CLEAN_ROOT / "orders"
INDEX_DIR = CLEAN_ROOT / "index"
LOG_PATH = CLEAN_ROOT / "oss_remaining_log.txt"
SKIP_PATH = CLEAN_ROOT / "index" / "oss_remaining_skipped.csv"
DONE_PATH = CLEAN_ROOT / "index" / "oss_remaining_done.csv"
ENV_PRODUCTION = REPO_ROOT / ".env.production"
OSSUTIL = CLEAN_ROOT / "tools" / "ossutil" / "ossutil-2.4.1-windows-amd64" / "ossutil.exe"
CHECKPOINT = CLEAN_ROOT / "tools" / "ossutil-checkpoint-remaining"

DEFAULT_BUCKET = "rysenworks-erp-media"
DEFAULT_ENDPOINT = "oss-cn-hongkong.aliyuncs.com"
DEFAULT_REGION = "cn-hongkong"
PREFIX = "archive"

UPLOAD_RE = re.compile(
    r"^upload\s+(.+?)\s+to\s+(oss://\S+?),\s+size:(\d+)",
    re.IGNORECASE,
)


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
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def ensure_oss_env() -> tuple[str, str, str]:
    file_env = load_dotenv(ENV_PRODUCTION)
    for key in (
        "OSS_ACCESS_KEY_ID",
        "OSS_ACCESS_KEY_SECRET",
        "OSS_BUCKET",
        "OSS_ENDPOINT",
        "OSS_REGION",
    ):
        if not os.environ.get(key) and file_env.get(key):
            os.environ[key] = file_env[key]
    if not os.environ.get("OSS_ACCESS_KEY_ID") or not os.environ.get("OSS_ACCESS_KEY_SECRET"):
        raise SystemExit("缺少 OSS_ACCESS_KEY_ID / OSS_ACCESS_KEY_SECRET")
    bucket = os.environ.get("OSS_BUCKET", "").strip() or DEFAULT_BUCKET
    endpoint = os.environ.get("OSS_ENDPOINT", "").strip() or DEFAULT_ENDPOINT
    region = os.environ.get("OSS_REGION", "").strip() or DEFAULT_REGION
    return bucket, endpoint, region


def list_remaining(bucket: str, endpoint: str, region: str) -> list[tuple[Path, str, int]]:
    """dry-run sync，解析尚未上传的本地文件列表。"""
    if not OSSUTIL.is_file():
        raise SystemExit(f"找不到 ossutil: {OSSUTIL}")
    CHECKPOINT.mkdir(parents=True, exist_ok=True)
    dest = f"oss://{bucket}/{PREFIX}/"
    cmd = [
        str(OSSUTIL),
        "sync",
        str(ORDERS_DIR),
        dest,
        "-e",
        endpoint,
        "--region",
        region,
        "--checkpoint-dir",
        str(CHECKPOINT),
        "--ignore-existing",
        "-n",
        "-f",
    ]
    log("LIST " + " ".join(cmd[:6]) + " ...")
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    text = (proc.stdout or "") + "\n" + (proc.stderr or "")
    items: list[tuple[Path, str, int]] = []
    for line in text.splitlines():
        m = UPLOAD_RE.search(line.strip())
        if not m:
            continue
        src = Path(m.group(1))
        oss_key = m.group(2)
        size = int(m.group(3))
        if src.is_file():
            items.append((src, oss_key, size))
    # 去重、按体积升序（先传小的）
    uniq: dict[str, tuple[Path, str, int]] = {}
    for src, key, size in items:
        uniq[str(src)] = (src, key, size)
    ordered = sorted(uniq.values(), key=lambda x: x[2])
    log(f"remaining files={len(ordered)} bytes={sum(x[2] for x in ordered)}")
    return ordered


def timeout_for_size(size: int) -> int:
    """按体积给超时：约 0.5MB/s 估算，最少 180s，最多 1800s。"""
    mb = max(size / (1024 * 1024), 1.0)
    return int(min(1800, max(180, mb / 0.5 + 120)))


def cp_one(
    src: Path,
    oss_uri: str,
    endpoint: str,
    region: str,
    size: int,
) -> tuple[bool, str]:
    CHECKPOINT.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(OSSUTIL),
        "cp",
        str(src),
        oss_uri,
        "-e",
        endpoint,
        "--region",
        region,
        "--checkpoint-dir",
        str(CHECKPOINT),
        "--bigfile-threshold",
        "20Mi",
        "--part-size",
        "16Mi",
        "--parallel",
        "2",
        "--connect-timeout",
        "120",
        "--read-timeout",
        "300",
        "--retry-times",
        "15",
        "-f",
    ]
    timeout = timeout_for_size(size)
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        if proc.returncode == 0:
            return True, "ok"
        err = ((proc.stderr or "") + (proc.stdout or ""))[-500:]
        return False, f"exit={proc.returncode} {err}"
    except subprocess.TimeoutExpired:
        return False, f"timeout>{timeout}s"


def append_csv(path: Path, row: dict[str, str], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = path.is_file()
    with path.open("a", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        if not exists:
            w.writeheader()
        w.writerow(row)


def main() -> None:
    if not ORDERS_DIR.is_dir():
        raise SystemExit(f"缺少 {ORDERS_DIR}")
    bucket, endpoint, region = ensure_oss_env()
    log("=== upload_remaining_to_oss start ===")
    log(f"bucket={bucket} prefix={PREFIX}/")

    remaining = list_remaining(bucket, endpoint, region)
    if not remaining:
        log("没有待传文件")
        log("=== upload_remaining_to_oss done ===")
        return

    fields = ["original_path", "oss_uri", "size", "status", "detail", "updated_at"]
    ok_n = fail_n = 0
    total = len(remaining)
    for i, (src, oss_uri, size) in enumerate(remaining, 1):
        # dry-run 有时给出 oss://bucket/archive/... 完整 URI
        if not oss_uri.startswith("oss://"):
            rel = src.relative_to(ORDERS_DIR).as_posix()
            oss_uri = f"oss://{bucket}/{PREFIX}/{rel}"
        mb = size / (1024 * 1024)
        log(f"[{i}/{total}] {mb:.1f}MB {src.name}")
        t0 = time.time()
        ok, detail = cp_one(src, oss_uri, endpoint, region, size)
        elapsed = time.time() - t0
        now = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        row = {
            "original_path": str(src),
            "oss_uri": oss_uri,
            "size": str(size),
            "status": "uploaded" if ok else "failed",
            "detail": detail if not ok else f"ok {elapsed:.1f}s",
            "updated_at": now,
        }
        if ok:
            ok_n += 1
            append_csv(DONE_PATH, row, fields)
            log(f"  OK {elapsed:.1f}s")
        else:
            fail_n += 1
            append_csv(SKIP_PATH, row, fields)
            log(f"  FAIL {detail}")
            # 清可能卡住的 checkpoint，避免拖累下一文件
            try:
                for p in CHECKPOINT.rglob("*.ucp"):
                    p.unlink(missing_ok=True)
            except OSError:
                pass

    log(f"summary uploaded={ok_n} failed_or_timeout={fail_n} total={total}")
    log(f"done_csv={DONE_PATH}")
    log(f"skip_csv={SKIP_PATH}")
    log("=== upload_remaining_to_oss done ===")
    if fail_n:
        sys.exit(2)


if __name__ == "__main__":
    main()
