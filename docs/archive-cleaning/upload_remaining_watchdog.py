# -*- coding: utf-8 -*-
"""补传剩余 archive 文件：ossutil sync + 卡死看门狗（超时杀进程、排除当前分片文件后继续）。"""
from __future__ import annotations

import json
import os
import subprocess
import time
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CLEAN_ROOT = Path(r"D:\clean data")
ORDERS_DIR = CLEAN_ROOT / "orders"
LOG_PATH = CLEAN_ROOT / "oss_remaining_log.txt"
EXCLUDE_FILE = CLEAN_ROOT / "tools" / "oss_stuck_excludes.txt"
CHECKPOINT = CLEAN_ROOT / "tools" / "ossutil-checkpoint-remaining"
OSSUTIL = CLEAN_ROOT / "tools" / "ossutil" / "ossutil-2.4.1-windows-amd64" / "ossutil.exe"
ENV_PRODUCTION = REPO_ROOT / ".env.production"

BUCKET = "rysenworks-erp-media"
ENDPOINT = "oss-cn-hongkong.aliyuncs.com"
REGION = "cn-hongkong"
PREFIX = "archive"
STALL_SECONDS = 180  # 进度不动超过 3 分钟视为卡死
MAX_ROUNDS = 80


def log(msg: str) -> None:
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_env() -> None:
    if not ENV_PRODUCTION.is_file():
        return
    for raw in ENV_PRODUCTION.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k.startswith("OSS_") and not os.environ.get(k):
            os.environ[k] = v


def read_excludes() -> list[str]:
    if not EXCLUDE_FILE.is_file():
        return []
    return [ln.strip() for ln in EXCLUDE_FILE.read_text(encoding="utf-8").splitlines() if ln.strip()]


def append_exclude(pattern: str) -> None:
    EXCLUDE_FILE.parent.mkdir(parents=True, exist_ok=True)
    existing = set(read_excludes())
    if pattern in existing:
        return
    with EXCLUDE_FILE.open("a", encoding="utf-8") as f:
        f.write(pattern + "\n")
    log(f"exclude += {pattern}")


def clear_checkpoints() -> None:
    if not CHECKPOINT.exists():
        return
    for p in CHECKPOINT.rglob("*"):
        if p.is_file():
            try:
                p.unlink()
            except OSError:
                pass


def current_stuck_file() -> str | None:
    """从 checkpoint ucp 读出当前卡住的本地文件。"""
    if not CHECKPOINT.exists():
        return None
    for p in CHECKPOINT.rglob("*.ucp"):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            fp = data.get("Data", {}).get("FilePath")
            if fp:
                return str(fp)
        except Exception:
            continue
    return None


def build_cmd() -> list[str]:
    CHECKPOINT.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(OSSUTIL),
        "sync",
        str(ORDERS_DIR),
        f"oss://{BUCKET}/{PREFIX}/",
        "-e",
        ENDPOINT,
        "--region",
        REGION,
        "--checkpoint-dir",
        str(CHECKPOINT),
        "--ignore-existing",
        "--bigfile-threshold",
        "30Mi",
        "--part-size",
        "16Mi",
        "-j",
        "1",
        "--parallel",
        "1",
        "--connect-timeout",
        "120",
        "--read-timeout",
        "600",
        "--retry-times",
        "8",
        "-f",
    ]
    for pat in read_excludes():
        cmd.extend(["--exclude", pat])
    return cmd


def parse_progress(text: str) -> tuple[int, int] | None:
    """返回 (done_objects, skipped_objects)。"""
    import re

    # Success or progress: done:(N objects... skipped:(M objects
    m = re.search(
        r"(?:Upload\.\.\. done|Upload done):\((\d+)\s+objects.*?\)\s*skipped:\((\d+)\s+objects",
        text.replace("\r", "\n"),
    )
    if m:
        return int(m.group(1)), int(m.group(2))
    m2 = re.search(r"Upload done:\((\d+)\s+objects", text.replace("\r", "\n"))
    if m2:
        return int(m2.group(1)), 0
    return None


def run_one_round() -> str:
    """
    跑一轮 sync。
    返回: success | stalled | failed
    """
    cmd = build_cmd()
    log("RUN " + " ".join(cmd[:8]) + " ... excludes=" + str(len(read_excludes())))
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    last_prog: tuple[int, int] | None = None
    last_change = time.time()
    buf = ""
    assert proc.stdout is not None
    while True:
        line = proc.stdout.readline()
        if line:
            buf = (buf + line)[-8000:]
            # 进度常在同一行用 \r 刷新
            for chunk in line.split("\r"):
                if not chunk.strip():
                    continue
                print(chunk.rstrip(), flush=True)
            prog = parse_progress(buf)
            if prog and prog != last_prog:
                last_prog = prog
                last_change = time.time()
                log(f"progress done={prog[0]} skipped={prog[1]}")
        elif proc.poll() is not None:
            break
        else:
            time.sleep(0.5)

        if time.time() - last_change > STALL_SECONDS and proc.poll() is None:
            log(f"STALL >{STALL_SECONDS}s, killing ossutil")
            proc.kill()
            try:
                proc.wait(timeout=15)
            except Exception:
                pass
            stuck = current_stuck_file()
            if stuck:
                # 用文件名级 exclude，尽量精确
                name = Path(stuck).name
                append_exclude(f"*/{name}")
            else:
                append_exclude("*/__stall_unknown__")
            clear_checkpoints()
            return "stalled"

    code = proc.returncode or 0
    if code == 0:
        log("sync round success")
        return "success"
    log(f"sync round failed exit={code}")
    return "failed"


def main() -> None:
    load_env()
    if not ORDERS_DIR.is_dir():
        raise SystemExit(f"missing {ORDERS_DIR}")
    if not OSSUTIL.is_file():
        raise SystemExit(f"missing {OSSUTIL}")
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    log("=== upload_remaining_watchdog start ===")
    for round_i in range(1, MAX_ROUNDS + 1):
        log(f"--- round {round_i}/{MAX_ROUNDS} ---")
        result = run_one_round()
        if result == "success":
            log("=== all remaining uploaded (or skipped by exclude) ===")
            return
        if result == "failed":
            # 失败也清 checkpoint 再试
            clear_checkpoints()
            time.sleep(3)
            continue
        # stalled -> already excluded, continue next round
        time.sleep(2)
    log("=== stopped: max rounds reached ===")
    raise SystemExit(2)


if __name__ == "__main__":
    main()
