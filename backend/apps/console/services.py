"""Read-mostly operational checks for the admin console. Every probe has a short timeout and
reports its own failure instead of raising, so one broken dependency never blanks the page."""

import logging
import os
import shutil
import time
from datetime import datetime
from datetime import timezone as dt_timezone
from pathlib import Path

import httpx
from django.conf import settings
from django.db import connection
from django.utils import timezone

from apps.common.oss_storage import ossConfigured
from apps.common.scheduler_state import schedulerStatus

logger = logging.getLogger(__name__)

PROBE_TIMEOUT_SECONDS = 3
BACKUP_ROOT = Path(os.getenv("BACKUP_ROOT", "/backups"))
FAILED_JOB_LIMIT = 50
DOCUMENT_FAILURE_LIMIT = 50


def _timed(probe):
    started = time.perf_counter()
    try:
        detail = probe()
        return {"ok": True, "latency_ms": int((time.perf_counter() - started) * 1000), "detail": detail or ""}
    except Exception as exc:
        logger.warning("console health probe failed probe=%s error=%s", probe.__name__, exc)
        return {
            "ok": False,
            "latency_ms": int((time.perf_counter() - started) * 1000),
            "detail": f"{type(exc).__name__}: {exc}"[:300],
        }


def _probeDatabase():
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        cursor.fetchone()


def _probeRedis():
    import django_rq

    django_rq.get_connection("pdf").ping()


def _probeGotenberg():
    if not settings.GOTENBERG_URL:
        raise RuntimeError("GOTENBERG_URL not configured")
    response = httpx.get(settings.GOTENBERG_URL.rstrip("/") + "/health", timeout=PROBE_TIMEOUT_SECONDS)
    response.raise_for_status()


def _probeOss():
    if not ossConfigured():
        raise RuntimeError("OSS credentials not configured, using local media storage")
    return settings.OSS_BUCKET


def healthOverview() -> dict:
    scheduler = schedulerStatus()
    return {
        "checked_at": timezone.now().isoformat(),
        "services": {
            "database": _timed(_probeDatabase),
            "redis": _timed(_probeRedis),
            "gotenberg": _timed(_probeGotenberg),
            "oss": _timed(_probeOss),
            "scheduler": {
                "ok": scheduler["alive"],
                "latency_ms": 0,
                "detail": (scheduler.get("heartbeat") or {}).get("at") or "",
            },
        },
        "scheduler": scheduler,
        "backup": latestBackup(),
    }


def _isoOrNone(value):
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=dt_timezone.utc)
    return value.isoformat()


def queueOverview() -> dict:
    import django_rq
    from rq import Worker
    from rq.registry import (
        DeferredJobRegistry,
        FailedJobRegistry,
        ScheduledJobRegistry,
        StartedJobRegistry,
    )

    queues = []
    for name in settings.RQ_QUEUES:
        queue = django_rq.get_queue(name)
        queues.append(
            {
                "name": name,
                "queued": queue.count,
                "started": StartedJobRegistry(queue=queue).count,
                "failed": FailedJobRegistry(queue=queue).count,
                "deferred": DeferredJobRegistry(queue=queue).count,
                "scheduled": ScheduledJobRegistry(queue=queue).count,
            }
        )
    workers = []
    for worker in Worker.all(connection=django_rq.get_connection("pdf")):
        job = worker.get_current_job()
        workers.append(
            {
                "name": worker.name,
                "state": worker.get_state(),
                "queues": worker.queue_names(),
                "last_heartbeat": _isoOrNone(worker.last_heartbeat),
                "current_job": job.func_name if job else "",
                "successful_jobs": getattr(worker, "successful_job_count", 0),
                "failed_jobs": getattr(worker, "failed_job_count", 0),
            }
        )
    return {"queues": queues, "workers": workers}


def _lastLine(text: str) -> str:
    lines = [line for line in (text or "").strip().splitlines() if line.strip()]
    return lines[-1][:300] if lines else ""


def failedJobs(queue_name: str) -> list[dict]:
    import django_rq
    from rq.job import Job
    from rq.registry import FailedJobRegistry

    queue = django_rq.get_queue(queue_name)
    registry = FailedJobRegistry(queue=queue)
    job_ids = registry.get_job_ids(0, FAILED_JOB_LIMIT - 1)
    items = []
    for job in Job.fetch_many(job_ids, connection=queue.connection):
        if job is None:
            continue
        items.append(
            {
                "id": job.id,
                "queue": queue_name,
                "func_name": job.func_name,
                "args": repr(job.args)[:200],
                "enqueued_at": _isoOrNone(job.enqueued_at),
                "ended_at": _isoOrNone(job.ended_at),
                "error": _lastLine(job.exc_info or ""),
            }
        )
    return items


def requeueFailedJob(queue_name: str, job_id: str) -> None:
    import django_rq
    from rq.registry import FailedJobRegistry

    registry = FailedJobRegistry(queue=django_rq.get_queue(queue_name))
    registry.requeue(job_id)
    logger.info("console requeued failed job queue=%s job_id=%s", queue_name, job_id)


def _documentSources():
    from apps.boms.models import Bom
    from apps.boms.tasks import enqueue_bom_document_generation
    from apps.logistics.models import Shipment
    from apps.logistics.tasks import enqueue_shipment_document_generation
    from apps.proformas.models import ProformaInvoice
    from apps.proformas.tasks import enqueue_proforma_document_generation

    return {
        "proforma": (ProformaInvoice, "pi_no", enqueue_proforma_document_generation),
        "bom": (Bom, "title", enqueue_bom_document_generation),
        "shipment": (Shipment, "invoice_no", enqueue_shipment_document_generation),
    }


DOCUMENT_KINDS = ("proforma", "bom", "shipment")


def documentFailures() -> list[dict]:
    items = []
    for kind, (model, label_field, _) in _documentSources().items():
        rows = (
            model.objects.filter(generation_status="failed")
            .select_related("order")
            .order_by("-updated_at")[:DOCUMENT_FAILURE_LIMIT]
        )
        for row in rows:
            items.append(
                {
                    "kind": kind,
                    "id": row.id,
                    "label": getattr(row, label_field, "") or "",
                    "order_id": row.order_id,
                    "order_no": row.order.order_no if row.order_id else "",
                    "error": (row.generation_error or "")[:300],
                    "updated_at": row.updated_at.isoformat(),
                }
            )
    items.sort(key=lambda item: item["updated_at"], reverse=True)
    return items[:DOCUMENT_FAILURE_LIMIT]


class DocumentRetryError(Exception):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def retryDocumentGeneration(kind: str, object_id: int, user_id: int) -> dict:
    sources = _documentSources()
    if kind not in sources:
        raise DocumentRetryError("CONSOLE_DOCUMENT_KIND_INVALID", "未知的单据类型")
    model, _, enqueue = sources[kind]
    instance = model.objects.filter(pk=object_id).first()
    if instance is None:
        raise DocumentRetryError("CONSOLE_DOCUMENT_NOT_FOUND", "单据不存在", status=404)
    if instance.generation_status != "failed":
        raise DocumentRetryError("CONSOLE_DOCUMENT_NOT_FAILED", "只有生成失败的单据可以重试", status=409)
    instance.generation_status = "pending"
    instance.generation_error = ""
    instance.save(update_fields=["generation_status", "generation_error", "updated_at"])
    enqueue(instance.id, user_id)
    logger.info("console retried document generation kind=%s id=%s user_id=%s", kind, object_id, user_id)
    return {"kind": kind, "id": instance.id, "generation_status": instance.generation_status}


def latestBackup() -> dict:
    """Backups live in /backups/<timestamp>/ (and /backups/weekly/<timestamp>/), mounted read-only."""
    if not BACKUP_ROOT.is_dir():
        return {"available": False, "path": str(BACKUP_ROOT), "latest": None}
    candidates = []
    for base in (BACKUP_ROOT, BACKUP_ROOT / "weekly"):
        if not base.is_dir():
            continue
        for entry in base.iterdir():
            if entry.is_dir() and entry.name != "weekly":
                candidates.append(entry)
    if not candidates:
        return {"available": True, "path": str(BACKUP_ROOT), "latest": None}
    latest = max(candidates, key=lambda entry: entry.stat().st_mtime)
    files = [item for item in latest.iterdir() if item.is_file()]
    modified = datetime.fromtimestamp(latest.stat().st_mtime, tz=dt_timezone.utc)
    return {
        "available": True,
        "path": str(BACKUP_ROOT),
        "latest": {
            "name": latest.name,
            "modified_at": modified.isoformat(),
            "age_hours": round((timezone.now() - modified).total_seconds() / 3600, 1),
            "files": [{"name": item.name, "size": item.stat().st_size} for item in files],
        },
    }


def _readCpuTimes():
    with open("/proc/stat", encoding="utf-8") as handle:
        parts = handle.readline().split()
    values = [int(part) for part in parts[1:]]
    idle = values[3] + (values[4] if len(values) > 4 else 0)
    return sum(values), idle


def _cpuPercent() -> float:
    total_before, idle_before = _readCpuTimes()
    time.sleep(0.3)
    total_after, idle_after = _readCpuTimes()
    total = total_after - total_before
    idle = idle_after - idle_before
    if total <= 0:
        return 0.0
    return round(100 * (1 - idle / total), 1)


def _meminfo() -> dict:
    values = {}
    with open("/proc/meminfo", encoding="utf-8") as handle:
        for line in handle:
            key, _, rest = line.partition(":")
            values[key] = int(rest.strip().split()[0]) * 1024
    return {"total": values.get("MemTotal", 0), "available": values.get("MemAvailable", 0)}


def hostResources() -> dict:
    """Host CPU, memory and disk as seen from inside the container via /proc."""
    try:
        cpu = _cpuPercent()
        memory = _meminfo()
        with open("/proc/loadavg", encoding="utf-8") as handle:
            load = [float(part) for part in handle.readline().split()[:3]]
        with open("/proc/uptime", encoding="utf-8") as handle:
            uptime = int(float(handle.readline().split()[0]))
        disk = shutil.disk_usage("/")
    except OSError as exc:
        logger.warning("host resource read failed error=%s", exc)
        return {"available": False, "detail": str(exc)}
    total = memory["total"]
    used = max(total - memory["available"], 0)
    return {
        "available": True,
        "cpu_percent": cpu,
        "memory_total": total,
        "memory_used": used,
        "memory_percent": round(100 * used / total, 1) if total else 0,
        "load_1": load[0],
        "load_5": load[1],
        "load_15": load[2],
        "uptime_seconds": uptime,
        "disk_total": disk.total,
        "disk_used": disk.used,
        "disk_percent": round(100 * disk.used / disk.total, 1) if disk.total else 0,
    }
