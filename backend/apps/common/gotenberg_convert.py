import logging
import os
import time

import httpx
from django.conf import settings

logger = logging.getLogger(__name__)

CONVERTIBLE_EXTENSIONS = {".xlsx", ".xls", ".docx"}
SPREADSHEET_EXTENSIONS = {".xlsx", ".xls"}


def is_convertible_filename(filename: str) -> bool:
    ext = os.path.splitext((filename or "").lower())[1]
    return ext in CONVERTIBLE_EXTENSIONS


def buildConvertOptions(original_name: str) -> dict[str, str]:
    """表格默认会被切成多张 A4；singlePageSheets 让整张表输出到一页。"""
    ext = os.path.splitext((original_name or "").lower())[1]
    if ext in SPREADSHEET_EXTENSIONS:
        return {"singlePageSheets": "true"}
    return {}


def convert_to_pdf(file_path: str, original_name: str) -> bytes | None:
    if not settings.GOTENBERG_URL:
        return None
    if not is_convertible_filename(original_name):
        return None
    if not file_path or not os.path.isfile(file_path):
        logger.warning("Gotenberg skip: file not found %s", file_path)
        return None

    file_size = os.path.getsize(file_path)
    max_bytes = getattr(settings, "GOTENBERG_CONVERT_MAX_BYTES", 20 * 1024 * 1024)
    if file_size > max_bytes:
        logger.warning("Gotenberg skip: file too large (%d bytes) %s", file_size, original_name)
        return None

    url = settings.GOTENBERG_URL.rstrip("/") + "/forms/libreoffice/convert"
    timeout = getattr(settings, "GOTENBERG_CONVERT_TIMEOUT", 120)
    started = time.perf_counter()

    options = buildConvertOptions(original_name)

    try:
        with open(file_path, "rb") as fh:
            files = {"files": (original_name or os.path.basename(file_path), fh)}
            with httpx.Client(timeout=timeout) as client:
                response = client.post(url, files=files, data=options)
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        if response.status_code != 200:
            logger.error(
                "Gotenberg convert failed status=%s elapsed_ms=%s file_size=%s file=%s body=%s",
                response.status_code,
                elapsed_ms,
                file_size,
                original_name,
                response.text[:500],
            )
            return None
        content = response.content
        if not content:
            logger.error(
                "Gotenberg convert empty response elapsed_ms=%s file_size=%s file=%s",
                elapsed_ms,
                file_size,
                original_name,
            )
            return None
        logger.info(
            "Gotenberg convert ok elapsed_ms=%s file_size=%s pdf_size=%s file=%s",
            elapsed_ms,
            file_size,
            len(content),
            original_name,
        )
        return content
    except Exception as exc:
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        logger.exception(
            "Gotenberg convert error elapsed_ms=%s file_size=%s file=%s: %s",
            elapsed_ms,
            file_size,
            original_name,
            exc,
        )
        return None


def save_preview_pdf(attachment, pdf_bytes: bytes) -> bool:
    from django.core.files.base import ContentFile

    stem = os.path.splitext(attachment.original_name or "preview")[0] or "preview"
    safe_stem = stem.replace("/", "_").replace("\\", "_")[:200]
    attachment.preview_pdf.save(f"{safe_stem}.pdf", ContentFile(pdf_bytes), save=True)
    return True
