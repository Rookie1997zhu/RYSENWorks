import json
import logging
import time
import uuid
from pathlib import Path

import django_rq
from django.conf import settings

from apps.hs_codes.services import HsImportError, import_hs_workbook, inspect_hs_workbook

logger = logging.getLogger(__name__)
IMPORT_DIR = Path("/tmp/hs-imports")
MAX_AGE_SECONDS = 24 * 60 * 60


def _purge_old():
    if not IMPORT_DIR.exists():
        return
    now = time.time()
    for path in IMPORT_DIR.iterdir():
        if path.is_file() and now - path.stat().st_mtime > MAX_AGE_SECONDS:
            path.unlink(missing_ok=True)


def save_import_upload(upload, user_id):
    IMPORT_DIR.mkdir(parents=True, exist_ok=True)
    _purge_old()
    token = uuid.uuid4().hex
    path = IMPORT_DIR / f"{token}.xlsx"
    with path.open("wb") as handle:
        for chunk in upload.chunks():
            handle.write(chunk)
    meta = {"user_id": user_id, "filename": upload.name}
    (IMPORT_DIR / f"{token}.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return token, path


def load_import_preview(token):
    path = IMPORT_DIR / f"{token}.xlsx"
    meta_path = IMPORT_DIR / f"{token}.json"
    if not path.exists() or not meta_path.exists():
        raise HsImportError("上传文件不存在或已过期")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    preview = inspect_hs_workbook(path)
    preview["id"] = token
    preview["filename"] = meta.get("filename") or ""
    return preview


def confirm_import_upload(token):
    path = IMPORT_DIR / f"{token}.xlsx"
    meta_path = IMPORT_DIR / f"{token}.json"
    if not path.exists():
        raise HsImportError("上传文件不存在或已过期")
    lines = import_hs_workbook(path)
    path.unlink(missing_ok=True)
    meta_path.unlink(missing_ok=True)
    rebuild = "started"
    try:
        django_rq.get_queue("hs").enqueue("apps.hs_vectors.jobs.rebuild_hs_vectors_job")
    except Exception:
        logger.exception("enqueue hs vector rebuild failed token=%s", token)
        rebuild = "pending"
    return {"lines": lines, "vector_rebuild": rebuild}


def discard_import_upload(token):
    for suffix in (".xlsx", ".json"):
        path = IMPORT_DIR / f"{token}{suffix}"
        path.unlink(missing_ok=True)
