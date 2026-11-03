from __future__ import annotations

import logging
import os
import tempfile
from pathlib import Path

from django.conf import settings
from django.core.files.storage import default_storage
from django.db import transaction
from django.utils import timezone

from apps.archive.extractors import ExtractError, extractQuoteRowsFromXlsx
from apps.archive.extractors.quote_xlsx import EXTRACT_METHOD
from apps.archive.models import ArchiveFile, HistoricalOrder, HistoricalQuote
from apps.common.oss_storage import AliyunOSSStorage, isOssStorage, ossConfigured

logger = logging.getLogger(__name__)


def resolveOrdersRoot(explicit: str | None = None) -> Path | None:
    if explicit:
        path = Path(explicit)
        return path if path.is_dir() else None
    env = (os.getenv("ARCHIVE_ORDERS_ROOT") or "").strip()
    if env:
        path = Path(env)
        if path.is_dir():
            return path
    configured = getattr(settings, "ARCHIVE_ORDERS_ROOT", "") or ""
    if configured:
        path = Path(configured)
        if path.is_dir():
            return path
    return None


def materializeArchiveFile(archive_file: ArchiveFile, *, orders_root: Path | None = None) -> tuple[str, bool]:
    """Return (local_path, is_temporary)."""
    name = (archive_file.oss_key or archive_file.original_path or "").replace("\\", "/")
    if not name.lower().endswith(".xlsx"):
        raise ExtractError("UNSUPPORTED_FORMAT", "仅支持 .xlsx 主报价文件")

    root = orders_root or resolveOrdersRoot()
    rel = (archive_file.original_path or "").replace("\\", "/").lstrip("/")
    if root and rel:
        local = root / Path(rel)
        if local.is_file():
            return str(local), False
        # Also try stripping leading customer folder mismatches by using oss key suffix.
    if archive_file.oss_key and archive_file.oss_key.startswith("archive/") and root:
        candidate = root / archive_file.oss_key[len("archive/") :]
        if candidate.is_file():
            return str(candidate), False

    if not ossConfigured() or not isOssStorage():
        raise ExtractError(
            "ARCHIVE_SOURCE_UNAVAILABLE",
            "本地订单目录未找到该文件，且当前环境未配置 OSS",
            details={"oss_key": archive_file.oss_key, "original_path": archive_file.original_path},
        )

    storage = default_storage
    if not isinstance(storage, AliyunOSSStorage):
        raise ExtractError("ARCHIVE_OSS_STORAGE_INVALID", "默认存储不是 Aliyun OSS")

    key = archive_file.oss_key
    if not storage.exists(key):
        raise ExtractError("ARCHIVE_OSS_MISSING", f"OSS 对象不存在: {key}")

    fd, tmp_path = tempfile.mkstemp(suffix=".xlsx")
    os.close(fd)
    try:
        with storage.open(key, "rb") as src, open(tmp_path, "wb") as dst:
            while True:
                chunk = src.read(1024 * 256)
                if not chunk:
                    break
                dst.write(chunk)
    except Exception:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise
    return tmp_path, True


def refreshOrderParseStatus(order: HistoricalOrder | None) -> None:
    if order is None:
        return
    files = list(
        ArchiveFile.objects.filter(
            historical_order=order,
            role=ArchiveFile.Role.PRIMARY_QUOTE,
        ).only("id", "parse_status", "oss_key", "original_path")
    )
    xlsx_files = [f for f in files if f.isXlsx]
    if not xlsx_files:
        order.parse_status = HistoricalOrder.ParseStatus.METADATA_ONLY
        order.save(update_fields=["parse_status", "updated_at"])
        return

    statuses = {f.parse_status for f in xlsx_files}
    if statuses == {ArchiveFile.ParseStatus.EXTRACTED}:
        order.parse_status = HistoricalOrder.ParseStatus.EXTRACTED
    elif ArchiveFile.ParseStatus.EXTRACTED in statuses and (
        ArchiveFile.ParseStatus.FAILED in statuses or ArchiveFile.ParseStatus.PENDING in statuses
    ):
        order.parse_status = HistoricalOrder.ParseStatus.EXTRACT_PARTIAL
    elif statuses == {ArchiveFile.ParseStatus.FAILED}:
        order.parse_status = HistoricalOrder.ParseStatus.EXTRACT_FAILED
    elif ArchiveFile.ParseStatus.PENDING in statuses:
        order.parse_status = HistoricalOrder.ParseStatus.PENDING_EXTRACT
    else:
        order.parse_status = HistoricalOrder.ParseStatus.EXTRACT_PARTIAL
    order.save(update_fields=["parse_status", "updated_at"])


@transaction.atomic
def persistQuoteDrafts(
    archive_file: ArchiveFile,
    drafts,
    *,
    replace_pending: bool = True,
    replace_all: bool = False,
) -> list[HistoricalQuote]:
    if replace_all:
        HistoricalQuote.objects.filter(source_file=archive_file).delete()
    elif replace_pending:
        HistoricalQuote.objects.filter(
            source_file=archive_file,
            review_status=HistoricalQuote.ReviewStatus.PENDING,
        ).delete()

    created = []
    for draft in drafts:
        created.append(
            HistoricalQuote.objects.create(
                historical_order=archive_file.historical_order,
                source_file=archive_file,
                product_name=draft.product_name,
                spec_summary=draft.spec_summary,
                qty=draft.qty,
                currency=draft.currency,
                unit_price=draft.unit_price,
                quote_date=draft.quote_date,
                extract_confidence=draft.extract_confidence,
                extract_method=EXTRACT_METHOD,
                raw_payload=draft.raw_payload,
                review_status=HistoricalQuote.ReviewStatus.PENDING,
            )
        )
    archive_file.parse_status = ArchiveFile.ParseStatus.EXTRACTED
    archive_file.save(update_fields=["parse_status", "updated_at"])
    refreshOrderParseStatus(archive_file.historical_order)
    return created


def markExtractFailed(archive_file: ArchiveFile, code: str, message: str) -> None:
    archive_file.parse_status = ArchiveFile.ParseStatus.FAILED
    archive_file.save(update_fields=["parse_status", "updated_at"])
    logger.warning(
        "archive extract failed file_id=%s code=%s message=%s oss_key=%s",
        archive_file.id,
        code,
        message,
        archive_file.oss_key,
    )
    refreshOrderParseStatus(archive_file.historical_order)


def extractPrimaryQuoteFile(
    archive_file: ArchiveFile,
    *,
    orders_root: Path | None = None,
    dry_run: bool = False,
    replace_all: bool = False,
) -> dict:
    if archive_file.role != ArchiveFile.Role.PRIMARY_QUOTE:
        raise ExtractError("ARCHIVE_ROLE_INVALID", "仅支持 primary_quote 文件")

    local_path = None
    is_temporary = False
    try:
        local_path, is_temporary = materializeArchiveFile(archive_file, orders_root=orders_root)
        drafts = extractQuoteRowsFromXlsx(
            local_path,
            source_hint=f"{archive_file.original_path} {archive_file.oss_key}",
        )
        if dry_run:
            return {
                "file_id": archive_file.id,
                "dry_run": True,
                "row_count": len(drafts),
                "confidences": {
                    "high": sum(1 for d in drafts if d.extract_confidence == "high"),
                    "medium": sum(1 for d in drafts if d.extract_confidence == "medium"),
                    "low": sum(1 for d in drafts if d.extract_confidence == "low"),
                },
                "sample": [
                    {
                        "product_name": d.product_name,
                        "spec_summary": d.spec_summary,
                        "qty": str(d.qty) if d.qty is not None else None,
                        "currency": d.currency,
                        "unit_price": str(d.unit_price) if d.unit_price is not None else None,
                        "quote_date": d.quote_date.isoformat() if d.quote_date else None,
                        "extract_confidence": d.extract_confidence,
                    }
                    for d in drafts[:5]
                ],
            }

        created = persistQuoteDrafts(archive_file, drafts, replace_all=replace_all)
        return {
            "file_id": archive_file.id,
            "dry_run": False,
            "created": len(created),
            "quote_ids": [q.id for q in created],
            "confidences": {
                "high": sum(1 for q in created if q.extract_confidence == "high"),
                "medium": sum(1 for q in created if q.extract_confidence == "medium"),
                "low": sum(1 for q in created if q.extract_confidence == "low"),
            },
        }
    except ExtractError as exc:
        if not dry_run:
            markExtractFailed(archive_file, exc.code, exc.message)
        raise
    except Exception as exc:
        if not dry_run:
            markExtractFailed(archive_file, "EXTRACT_UNEXPECTED", str(exc)[:180])
        raise
    finally:
        if is_temporary and local_path and os.path.isfile(local_path):
            try:
                os.remove(local_path)
            except OSError:
                logger.warning("temp quote file delete failed path=%s", local_path, exc_info=True)


def enqueuePrimaryQuoteExtract(file_id: int) -> str:
    import django_rq

    queue = django_rq.get_queue("archive")
    job = queue.enqueue(
        "apps.archive.tasks.extractPrimaryQuoteJob",
        file_id,
        job_timeout=600,
        result_ttl=3600,
        failure_ttl=86400,
    )
    ArchiveFile.objects.filter(pk=file_id).update(
        parse_status=ArchiveFile.ParseStatus.PENDING,
        updated_at=timezone.now(),
    )
    return job.id
