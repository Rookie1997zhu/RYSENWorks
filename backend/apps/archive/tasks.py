from __future__ import annotations

import logging

from apps.archive.extractors import ExtractError
from apps.archive.models import ArchiveFile
from apps.archive.services import extractPrimaryQuoteFile

logger = logging.getLogger(__name__)


def extractPrimaryQuoteJob(file_id: int) -> dict:
    archive_file = ArchiveFile.objects.select_related("historical_order").filter(pk=file_id).first()
    if archive_file is None:
        logger.error("archive extract job missing file_id=%s", file_id)
        return {"ok": False, "code": "NOT_FOUND", "file_id": file_id}

    try:
        result = extractPrimaryQuoteFile(archive_file, dry_run=False)
        logger.info(
            "archive extract job ok file_id=%s created=%s",
            file_id,
            result.get("created"),
        )
        return {"ok": True, **result}
    except ExtractError as exc:
        logger.warning(
            "archive extract job ExtractError file_id=%s code=%s message=%s",
            file_id,
            exc.code,
            exc.message,
        )
        return {"ok": False, "file_id": file_id, "code": exc.code, "message": exc.message}
    except Exception:
        logger.exception("archive extract job unexpected file_id=%s", file_id)
        return {"ok": False, "file_id": file_id, "code": "EXTRACT_UNEXPECTED"}
