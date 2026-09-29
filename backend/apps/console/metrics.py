import json

from django.core.cache import cache
from django.utils import timezone

CONTAINER_STATS_KEY = "console:container_stats"
CONTAINER_STATS_TTL = 180


def _percent(raw) -> float | None:
    text = str(raw or "").strip().rstrip("%")
    try:
        return round(float(text), 1)
    except ValueError:
        return None


def storeContainerStats(lines: str) -> int:
    containers = []
    for line in lines.splitlines():
        text = line.strip()
        if not text.startswith("{"):
            continue
        try:
            row = json.loads(text)
        except json.JSONDecodeError:
            continue
        containers.append(
            {
                "name": row.get("Name") or "",
                "cpu_percent": _percent(row.get("CPUPerc")),
                "memory_usage": row.get("MemUsage") or "",
                "memory_percent": _percent(row.get("MemPerc")),
            }
        )
    cache.set(
        CONTAINER_STATS_KEY,
        {"collected_at": timezone.now().isoformat(), "containers": containers},
        CONTAINER_STATS_TTL,
    )
    return len(containers)


def containerStats() -> dict:
    payload = cache.get(CONTAINER_STATS_KEY)
    if not payload:
        return {"collected_at": None, "containers": []}
    return payload
