"""Scheduler heartbeat / last-run bookkeeping stored in the Django cache (Redis in compose).

Keys carry a TTL on purpose: Redis runs with volatile-lru, so only keys with TTL may be evicted
and RQ queues (no TTL) are never touched.
"""

from datetime import datetime

from django.core.cache import cache
from django.utils import timezone

HEARTBEAT_KEY = "scheduler:heartbeat"
LAST_RUNS_KEY = "scheduler:last_runs"
HEARTBEAT_TTL_SECONDS = 60 * 60
LAST_RUNS_TTL_SECONDS = 15 * 24 * 60 * 60
# Loop sleeps in chunks of this size, so a heartbeat older than ~2 chunks means the loop is stuck.
HEARTBEAT_INTERVAL_SECONDS = 300
HEARTBEAT_STALE_SECONDS = HEARTBEAT_INTERVAL_SECONDS * 3


def markSchedulerHeartbeat(next_run_at=None) -> None:
    cache.set(
        HEARTBEAT_KEY,
        {
            "at": timezone.now().isoformat(),
            "next_run_at": next_run_at.isoformat() if next_run_at else None,
        },
        HEARTBEAT_TTL_SECONDS,
    )


def recordSchedulerJob(job: str, ok: bool, detail) -> None:
    runs = cache.get(LAST_RUNS_KEY) or {}
    runs[job] = {"at": timezone.now().isoformat(), "ok": ok, "detail": str(detail)[:500]}
    cache.set(LAST_RUNS_KEY, runs, LAST_RUNS_TTL_SECONDS)


def schedulerStatus() -> dict:
    heartbeat = cache.get(HEARTBEAT_KEY)
    alive = False
    if heartbeat and heartbeat.get("at"):
        age = (timezone.now() - datetime.fromisoformat(heartbeat["at"])).total_seconds()
        alive = age <= HEARTBEAT_STALE_SECONDS
    return {
        "alive": alive,
        "heartbeat": heartbeat,
        "last_runs": cache.get(LAST_RUNS_KEY) or {},
    }
