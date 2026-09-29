"""Release jobs are created by the admin API and claimed by the host agent.

The agent has no token. It talks to these helpers through manage.py inside the
backend container, and it can only move a job through the fixed status set.
"""

import logging
from datetime import timedelta

from django.core.cache import cache
from django.db import connection, transaction
from django.utils import timezone

from apps.console.models import ReleaseJob

logger = logging.getLogger(__name__)

HEARTBEAT_KEY = "release:agent:heartbeat"
HEARTBEAT_TTL_SECONDS = 60
STALE_AFTER = timedelta(minutes=60)
LOG_TAIL_BYTES = 200 * 1024
ACTIVE_STATUSES = (ReleaseJob.Status.PENDING, ReleaseJob.Status.RUNNING)
RELEASE_LOCK_KEY = 824201


def touchAgentHeartbeat():
    cache.set(HEARTBEAT_KEY, timezone.now().isoformat(), HEARTBEAT_TTL_SECONDS)


def agentOnline() -> bool:
    return cache.get(HEARTBEAT_KEY) is not None


def tailLog(existing: str, incoming: str) -> str:
    combined = f"{existing or ''}{incoming or ''}"
    raw = combined.encode("utf-8")
    if len(raw) <= LOG_TAIL_BYTES:
        return combined
    return raw[-LOG_TAIL_BYTES:].decode("utf-8", errors="ignore")


def _lockReleaseSlot():
    if connection.vendor != "postgresql":
        return
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [RELEASE_LOCK_KEY])


def releaseInProgress() -> bool:
    return ReleaseJob.objects.filter(status__in=ACTIVE_STATUSES).exists()


def createReleaseJob(*, target: str, user):
    """Return (job, None) or (None, error_code) when another job is active."""
    with transaction.atomic():
        _lockReleaseSlot()
        if releaseInProgress():
            return None, "RELEASE_JOB_IN_PROGRESS"
        job = ReleaseJob.objects.create(target=target, requested_by=user)
    logger.info("release job created id=%s target=%s user=%s", job.id, target, getattr(user, "id", ""))
    return job, None


def cancelReleaseJob(job_id: int):
    """Return (job, None) or (None, error_code)."""
    with transaction.atomic():
        job = ReleaseJob.objects.select_for_update().filter(pk=job_id).first()
        if job is None:
            return None, "NOT_FOUND"
        if job.status != ReleaseJob.Status.PENDING:
            return None, "RELEASE_JOB_NOT_CANCELLABLE"
        job.status = ReleaseJob.Status.CANCELLED
        job.finished_at = timezone.now()
        job.save(update_fields=["status", "finished_at"])
    return job, None


def markStaleReleaseJobs():
    deadline = timezone.now() - STALE_AFTER
    with transaction.atomic():
        stale = ReleaseJob.objects.select_for_update().filter(
            status=ReleaseJob.Status.RUNNING,
            started_at__lt=deadline,
        )
        now = timezone.now()
        for job in stale:
            job.status = ReleaseJob.Status.FAILED
            job.error_code = "RELEASE_JOB_STALE"
            job.finished_at = now
            job.log = tailLog(job.log, "任务超过 60 分钟未结束，已标记失败\n")
            job.save(update_fields=["status", "error_code", "finished_at", "log"])
            logger.warning("release job stale id=%s", job.id)


def claimNextRelease():
    """Mark the oldest pending job running and return it, or None."""
    touchAgentHeartbeat()
    markStaleReleaseJobs()
    with transaction.atomic():
        job = (
            ReleaseJob.objects.select_for_update()
            .filter(status=ReleaseJob.Status.PENDING)
            .order_by("created_at", "id")
            .first()
        )
        if job is None:
            return None
        job.status = ReleaseJob.Status.RUNNING
        job.started_at = timezone.now()
        job.save(update_fields=["status", "started_at"])
    logger.info("release job claimed id=%s target=%s", job.id, job.target)
    return job


def reportReleaseJob(
    job_id: int,
    *,
    status: str,
    log_text: str = "",
    error_code: str = "",
    migrations=None,
    backup_file: str = "",
):
    with transaction.atomic():
        job = ReleaseJob.objects.select_for_update().filter(pk=job_id).first()
        if job is None:
            return None
        job.log = tailLog(job.log, log_text)
        update_fields = ["log"]
        if job.status == ReleaseJob.Status.RUNNING and status in (
            ReleaseJob.Status.RUNNING,
            ReleaseJob.Status.SUCCEEDED,
            ReleaseJob.Status.FAILED,
        ):
            job.status = status
            update_fields.append("status")
            if status in (ReleaseJob.Status.SUCCEEDED, ReleaseJob.Status.FAILED):
                job.finished_at = timezone.now()
                update_fields.append("finished_at")
        if error_code:
            job.error_code = error_code[:64]
            update_fields.append("error_code")
        if migrations:
            job.migrations_applied = list(migrations)
            update_fields.append("migrations_applied")
        if backup_file:
            job.backup_file = backup_file[:255]
            update_fields.append("backup_file")
        job.save(update_fields=update_fields)
    return job
