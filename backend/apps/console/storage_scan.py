"""Full media scan: prefix totals, largest files, and orphan objects. Never deletes."""

import heapq
import logging
import os
import re
from datetime import datetime, timedelta
from itertools import chain
from datetime import timezone as dt_timezone

import django_rq
from django.conf import settings
from django.core.files.storage import default_storage
from django.utils import timezone

from apps.accounting.models import AccountingAttachment
from apps.announcements.models import Announcement, AnnouncementAttachment
from apps.approvals.models import ApprovalAttachment
from apps.boms.models import BomImage
from apps.common.oss_storage import isOssStorage
from apps.console.models import StorageScanReport
from apps.inventory.models import StockItem
from apps.orders.models import Order, StageAttachment
from apps.orders.rich_media_urls import extractRichFilesObjectName
from apps.proformas.models import ProformaImage

logger = logging.getLogger(__name__)

KNOWN_PREFIXES = (
    "stage_files",
    "stage_previews",
    "rich_files",
    "bom_images",
    "proforma_images",
    "stock_images",
    "approvals",
    "accounting",
    "announcements",
)
OTHER_PREFIX = "other"
KEEP_REPORTS = 30
ORPHAN_GRACE = timedelta(hours=24)
LARGE_LIMIT = 50
ORPHAN_LIST_LIMIT = 100
SCAN_JOB_TIMEOUT = 600
STALE_AFTER = timedelta(hours=2)

_SRC_RE = re.compile(r"""(?:src|href)\s*=\s*(?P<q>["'])(?P<url>.*?)(?P=q)""", re.IGNORECASE)
_BARE_RE = re.compile(r"rich_files/[^\s\"'<>]+")


class StorageScanBusy(Exception):
    """A scan is already pending or running."""


def _normalize_key(name: str) -> str:
    return (name or "").replace("\\", "/").lstrip("/")


def _prefix(key: str) -> str:
    head = key.split("/", 1)[0]
    if head in KNOWN_PREFIXES:
        return head
    return OTHER_PREFIX


def _as_aware(value):
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=dt_timezone.utc)
        return value
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=dt_timezone.utc)
    return None


def _field_names(queryset, field: str):
    names = set()
    for name in queryset.exclude(**{field: ""}).values_list(field, flat=True).iterator():
        key = _normalize_key(name)
        if key:
            names.add(key)
    return names


def referencedObjectNames() -> set[str]:
    names = set()
    names |= _field_names(StageAttachment.objects.all(), "file")
    names |= _field_names(StageAttachment.objects.all(), "preview_pdf")
    names |= _field_names(BomImage.objects.all(), "file")
    names |= _field_names(ProformaImage.objects.all(), "file")
    names |= _field_names(StockItem.objects.all(), "image")
    names |= _field_names(ApprovalAttachment.objects.all(), "file")
    names |= _field_names(AccountingAttachment.objects.all(), "file")
    names |= _field_names(AnnouncementAttachment.objects.all(), "file")
    html_rows = chain(
        Order.objects.exclude(image_html="").values_list("image_html", flat=True).iterator(),
        Announcement.objects.values_list("body_html", flat=True).iterator(),
    )
    for html in html_rows:
        text = html or ""
        for match in _SRC_RE.finditer(text):
            key = extractRichFilesObjectName(match.group("url"))
            if key:
                names.add(key)
        for match in _BARE_RE.finditer(text):
            key = extractRichFilesObjectName(match.group(0))
            if key:
                names.add(key)
    return names


def orderNumberByObject() -> dict[str, str]:
    mapping = {}
    pairs = (
        (StageAttachment.objects.exclude(file=""), "file", "order__order_no"),
        (StageAttachment.objects.exclude(preview_pdf=""), "preview_pdf", "order__order_no"),
        (BomImage.objects.exclude(file=""), "file", "bom__order__order_no"),
        (ProformaImage.objects.exclude(file=""), "file", "proforma__order__order_no"),
    )
    for queryset, field, order_field in pairs:
        for name, order_no in queryset.values_list(field, order_field).iterator():
            key = _normalize_key(name)
            if key and order_no:
                mapping[key] = order_no
    return mapping


def summarizeObjects(objects, referenced: set[str], order_map: dict[str, str], now=None) -> dict:
    now = now or timezone.now()
    grace_before = now - ORPHAN_GRACE
    prefixes = {name: {"prefix": name, "bytes": 0, "count": 0} for name in (*KNOWN_PREFIXES, OTHER_PREFIX)}
    total_bytes = 0
    object_count = 0
    largest = []
    orphan_count = 0
    orphan_bytes = 0
    orphan_items = []
    for item in objects:
        key = _normalize_key(item.get("key") or "")
        if not key or key.endswith("/"):
            continue
        size = int(item.get("size") or 0)
        object_count += 1
        total_bytes += size
        bucket = prefixes[_prefix(key)]
        bucket["bytes"] += size
        bucket["count"] += 1
        entry = (size, key)
        if len(largest) < LARGE_LIMIT:
            heapq.heappush(largest, entry)
        elif size > largest[0][0]:
            heapq.heapreplace(largest, entry)
        if key in referenced:
            continue
        modified = _as_aware(item.get("modified_at"))
        if modified is None or modified >= grace_before:
            continue
        orphan_count += 1
        orphan_bytes += size
        if len(orphan_items) < ORPHAN_LIST_LIMIT:
            orphan_items.append(
                {"key": key, "bytes": size, "modified_at": modified.isoformat()}
            )
    large_files = [
        {"key": key, "bytes": size, "order_no": order_map.get(key, "")}
        for size, key in sorted(largest, key=lambda item: item[0], reverse=True)
    ]
    return {
        "total_bytes": total_bytes,
        "object_count": object_count,
        "prefixes": list(prefixes.values()),
        "large_files": large_files,
        "orphans": {"count": orphan_count, "bytes": orphan_bytes, "items": orphan_items},
    }


def _iter_oss():
    import oss2

    bucket = default_storage.bucket
    for obj in oss2.ObjectIterator(bucket):
        yield {"key": obj.key, "size": obj.size, "modified_at": obj.last_modified}


def _iter_local():
    root = str(settings.MEDIA_ROOT or "")
    if not root or not os.path.isdir(root):
        return
    for current, _dirs, files in os.walk(root):
        for name in files:
            path = os.path.join(current, name)
            try:
                stat = os.stat(path)
            except OSError:
                continue
            key = os.path.relpath(path, root).replace("\\", "/")
            yield {
                "key": key,
                "size": stat.st_size,
                "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=dt_timezone.utc),
            }


def scanStorage() -> dict:
    referenced = referencedObjectNames()
    order_map = orderNumberByObject()
    objects = _iter_oss() if isOssStorage() else _iter_local()
    return summarizeObjects(objects, referenced, order_map)


def _trim_reports():
    keep = list(StorageScanReport.objects.order_by("-id").values_list("id", flat=True)[:KEEP_REPORTS])
    if keep:
        StorageScanReport.objects.exclude(id__in=keep).delete()


def _fail_stale():
    cutoff = timezone.now() - STALE_AFTER
    StorageScanReport.objects.filter(
        status__in=[StorageScanReport.Status.PENDING, StorageScanReport.Status.RUNNING],
        started_at__lt=cutoff,
    ).update(status=StorageScanReport.Status.FAILED, error="scan timed out", finished_at=timezone.now())


def runStorageScan(report_id: int) -> dict:
    report = StorageScanReport.objects.get(pk=report_id)
    report.status = StorageScanReport.Status.RUNNING
    if report.started_at is None:
        report.started_at = timezone.now()
    report.save(update_fields=["status", "started_at"])
    try:
        summary = scanStorage()
    except Exception as exc:
        report.status = StorageScanReport.Status.FAILED
        report.error = f"{type(exc).__name__}: {exc}"[:2000]
        report.finished_at = timezone.now()
        report.save(update_fields=["status", "error", "finished_at"])
        logger.exception("storage scan failed report=%s", report_id)
        raise
    report.status = StorageScanReport.Status.SUCCEEDED
    report.summary = summary
    report.error = ""
    report.finished_at = timezone.now()
    report.save(update_fields=["status", "summary", "error", "finished_at"])
    _trim_reports()
    logger.info(
        "storage scan finished report=%s objects=%s bytes=%s",
        report_id,
        summary["object_count"],
        summary["total_bytes"],
    )
    return summary


def enqueueStorageScan() -> StorageScanReport:
    _fail_stale()
    busy = StorageScanReport.objects.filter(
        status__in=[StorageScanReport.Status.PENDING, StorageScanReport.Status.RUNNING]
    ).exists()
    if busy:
        raise StorageScanBusy()
    report = StorageScanReport.objects.create(
        status=StorageScanReport.Status.PENDING,
        started_at=timezone.now(),
    )
    django_rq.get_queue("notify").enqueue(runStorageScan, report.id, job_timeout=SCAN_JOB_TIMEOUT)
    return report


def runScheduledStorageScan() -> dict:
    """Run inside the daily scheduler process. Does not also enqueue a worker job."""
    _fail_stale()
    busy = StorageScanReport.objects.filter(
        status__in=[StorageScanReport.Status.PENDING, StorageScanReport.Status.RUNNING]
    ).exists()
    if busy:
        return {"skipped": "in_progress"}
    report = StorageScanReport.objects.create(
        status=StorageScanReport.Status.PENDING,
        started_at=timezone.now(),
    )
    runStorageScan(report.id)
    return {"report_id": report.id}


def latestStoragePayload() -> dict:
    report = StorageScanReport.objects.order_by("-id").first()
    since = timezone.now() - timedelta(days=30)
    history = {}
    rows = StorageScanReport.objects.filter(
        status=StorageScanReport.Status.SUCCEEDED,
        finished_at__gte=since,
    ).order_by("finished_at")
    for row in rows:
        day = timezone.localtime(row.finished_at).date().isoformat()
        summary = row.summary or {}
        history[day] = {
            "date": day,
            "total_bytes": summary.get("total_bytes", 0),
            "object_count": summary.get("object_count", 0),
        }
    payload = None
    if report is not None:
        payload = {
            "id": report.id,
            "status": report.status,
            "started_at": report.started_at.isoformat() if report.started_at else None,
            "finished_at": report.finished_at.isoformat() if report.finished_at else None,
            "error": report.error,
            "summary": report.summary or {},
        }
    return {"report": payload, "history": list(history.values())}
