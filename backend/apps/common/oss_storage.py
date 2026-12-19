from __future__ import annotations

import logging
import mimetypes
import os
from datetime import datetime, timezone
from io import BytesIO

import oss2
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured, SuspiciousFileOperation
from django.core.files.base import File
from django.core.files.storage import Storage
from django.db import transaction
from django.utils.deconstruct import deconstructible
from django.utils.functional import cached_property

logger = logging.getLogger(__name__)

# Keep OSS HTTP calls from hanging gunicorn workers (seconds).
OSS_CONNECT_TIMEOUT = float(os.getenv("OSS_CONNECT_TIMEOUT", "8"))


def ossConfigured() -> bool:
    return bool(
        getattr(settings, "OSS_ACCESS_KEY_ID", "")
        and getattr(settings, "OSS_ACCESS_KEY_SECRET", "")
        and getattr(settings, "OSS_BUCKET", "")
        and getattr(settings, "OSS_ENDPOINT", "")
    )


def isOssStorage(storage: Storage | None = None) -> bool:
    from django.core.files.storage import default_storage

    target = storage or default_storage
    return isinstance(target, AliyunOSSStorage)


def safeDeleteStorageNames(names: list[str] | tuple[str, ...]) -> None:
    """Best-effort storage deletes; never raise to the request path."""
    from django.core.files.storage import default_storage

    for name in names:
        if not name:
            continue
        try:
            default_storage.delete(name)
        except Exception:
            logger.warning("storage delete failed name=%s", name, exc_info=True)


def scheduleStorageDeletesAfterCommit(names: list[str] | tuple[str, ...]) -> None:
    """Delete storage objects after the current DB transaction commits."""
    cleaned = [n for n in names if n]
    if not cleaned:
        return

    def _run():
        safeDeleteStorageNames(cleaned)

    transaction.on_commit(_run)


class _OssChunkStream:
    """对 oss2 GetObjectResult 的按块只读包装，确保关闭时释放底层连接。"""

    def __init__(self, result):
        self._result = result
        self._closed = False

    def read(self, size: int = 1024 * 64) -> bytes:
        if self._closed:
            return b""
        if size is None or size <= 0:
            size = 1024 * 64
        return self._result.read(size)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            close_fn = getattr(self._result, "close", None)
            if callable(close_fn):
                close_fn()
        finally:
            resp = getattr(self._result, "resp", None)
            release = getattr(resp, "release_conn", None)
            if callable(release):
                try:
                    release()
                except Exception:
                    pass
            resp_close = getattr(resp, "close", None)
            if callable(resp_close):
                try:
                    resp_close()
                except Exception:
                    pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False


@deconstructible
class AliyunOSSStorage(Storage):
    """Django storage backend backed by Aliyun OSS (private bucket + signed URLs)."""

    def __init__(
        self,
        access_key_id=None,
        access_key_secret=None,
        bucket_name=None,
        endpoint=None,
        region=None,
        signed_url_expires=None,
        use_accelerate=None,
    ):
        self.access_key_id = access_key_id or getattr(settings, "OSS_ACCESS_KEY_ID", "")
        self.access_key_secret = access_key_secret or getattr(settings, "OSS_ACCESS_KEY_SECRET", "")
        self.bucket_name = bucket_name or getattr(settings, "OSS_BUCKET", "")
        self.endpoint = (endpoint or getattr(settings, "OSS_ENDPOINT", "")).replace("https://", "").replace(
            "http://", ""
        )
        self.region = region or getattr(settings, "OSS_REGION", "")
        self.signed_url_expires = int(
            signed_url_expires
            if signed_url_expires is not None
            else getattr(settings, "OSS_SIGNED_URL_EXPIRES", 3600)
        )
        self.use_accelerate = bool(
            use_accelerate
            if use_accelerate is not None
            else getattr(settings, "OSS_USE_ACCELERATE", False)
        )
        if not all([self.access_key_id, self.access_key_secret, self.bucket_name, self.endpoint]):
            raise ImproperlyConfigured("OSS storage requires ACCESS_KEY, SECRET, BUCKET and ENDPOINT")

    @cached_property
    def bucket(self) -> oss2.Bucket:
        auth = oss2.Auth(self.access_key_id, self.access_key_secret)
        endpoint = self.endpoint
        if self.use_accelerate and "accelerate" not in endpoint:
            endpoint = "oss-accelerate.aliyuncs.com"
        return oss2.Bucket(
            auth,
            f"https://{endpoint}",
            self.bucket_name,
            connect_timeout=OSS_CONNECT_TIMEOUT,
        )

    def _normalize_name(self, name: str) -> str:
        name = (name or "").replace("\\", "/").lstrip("/")
        if not name or name.startswith("../") or "/../" in f"/{name}/":
            raise SuspiciousFileOperation(f"Invalid OSS object name: {name!r}")
        return name

    def _save(self, name, content):
        name = self._normalize_name(name)
        content.open()
        try:
            data = content.read()
        finally:
            content.close()
        content_type = getattr(content, "content_type", None) or mimetypes.guess_type(name)[0]
        headers = {}
        if content_type:
            headers["Content-Type"] = content_type
        self.bucket.put_object(name, data, headers=headers or None)
        return name

    def _open(self, name, mode="rb"):
        name = self._normalize_name(name)
        result = self.bucket.get_object(name)
        body = result.read()
        buffer = BytesIO(body)
        buffer.name = name
        buffer.mode = mode
        return File(buffer, name)

    def openStream(self, name: str):
        """单次 GET 按块读取 OSS 对象，避免整文件读入内存；退出或异常时释放连接。"""
        name = self._normalize_name(name)
        result = self.bucket.get_object(name)
        return _OssChunkStream(result)

    def openRange(self, name: str, start: int, end: int):
        """Fetch a byte range from OSS without loading the whole object into memory."""
        name = self._normalize_name(name)
        return self.bucket.get_object(name, byte_range=(start, end))

    def statObject(self, name: str) -> tuple[bool, int]:
        """Return (exists, size) with a single HEAD request."""
        name = self._normalize_name(name)
        try:
            meta = self.bucket.head_object(name)
        except oss2.exceptions.NoSuchKey:
            return False, 0
        except oss2.exceptions.OssError as exc:
            if getattr(exc, "status", None) == 404:
                return False, 0
            raise
        size = int(meta.headers.get("Content-Length", 0))
        return True, size

    def delete(self, name):
        name = self._normalize_name(name)
        try:
            self.bucket.delete_object(name)
        except oss2.exceptions.NoSuchKey:
            pass
        except oss2.exceptions.OssError as exc:
            if getattr(exc, "status", None) == 404:
                return
            logger.warning("OSS delete OssError name=%s status=%s", name, getattr(exc, "status", None), exc_info=True)
        except Exception:
            logger.warning("OSS delete failed name=%s", name, exc_info=True)

    def exists(self, name):
        name = self._normalize_name(name)
        return self.bucket.object_exists(name)

    def size(self, name):
        name = self._normalize_name(name)
        meta = self.bucket.get_object_meta(name)
        return int(meta.headers.get("Content-Length", 0))

    def url(self, name):
        return self.generateSignedUrl(name)

    @cached_property
    def signBucket(self) -> oss2.Bucket:
        """Bucket used only for signed URLs; may use custom CNAME domain."""
        auth = oss2.Auth(self.access_key_id, self.access_key_secret)
        custom = (getattr(settings, "OSS_CUSTOM_DOMAIN", "") or "").strip()
        if custom:
            custom = custom.replace("https://", "").replace("http://", "").rstrip("/")
            return oss2.Bucket(
                auth,
                f"https://{custom}",
                self.bucket_name,
                is_cname=True,
                connect_timeout=OSS_CONNECT_TIMEOUT,
            )
        endpoint = self.endpoint
        if self.use_accelerate and "accelerate" not in endpoint:
            endpoint = "oss-accelerate.aliyuncs.com"
        return oss2.Bucket(
            auth,
            f"https://{endpoint}",
            self.bucket_name,
            connect_timeout=OSS_CONNECT_TIMEOUT,
        )

    def generateSignedUrl(self, name: str, expires: int | None = None, *, as_attachment: bool = False, filename: str = "") -> str:
        name = self._normalize_name(name)
        expires = int(expires if expires is not None else self.signed_url_expires)
        safe = (filename or os.path.basename(name) or "download").replace('"', "")
        params = {}
        if as_attachment:
            params["response-content-disposition"] = f'attachment; filename="{safe}"'
        else:
            # Do not set response-content-type: Aliyun OSS rejects overriding it
            # ("Can not override response header on content-type") when the object
            # already has Content-Type. Object metadata from upload is enough for img preview.
            params["response-content-disposition"] = f'inline; filename="{safe}"'
        return self.signBucket.sign_url("GET", name, expires, params=params)

    def get_accessed_time(self, name):
        return self.get_modified_time(name)

    def get_created_time(self, name):
        return self.get_modified_time(name)

    def get_modified_time(self, name):
        name = self._normalize_name(name)
        meta = self.bucket.head_object(name)
        last_modified = meta.headers.get("Last-Modified")
        if not last_modified:
            return datetime.now(timezone.utc)
        # e.g. Tue, 28 Aug 2026 09:00:00 GMT
        from email.utils import parsedate_to_datetime

        return parsedate_to_datetime(last_modified)

    def path(self, name):
        raise NotImplementedError("OSS storage has no local filesystem path")


def materializeStorageFile(file_field, *, suffix: str = "") -> tuple[str, bool]:
    """Return a local filesystem path for file_field.

    Returns (path, is_temporary). Caller must delete temporary files when is_temporary.
    """
    import tempfile

    if not file_field or not getattr(file_field, "name", None):
        raise FileNotFoundError("empty file field")

    storage = file_field.storage
    name = file_field.name

    if hasattr(storage, "path") and not isinstance(storage, AliyunOSSStorage):
        try:
            local_path = storage.path(name)
            if os.path.isfile(local_path):
                return local_path, False
        except NotImplementedError:
            pass

    if not storage.exists(name):
        raise FileNotFoundError(name)

    ext = suffix or os.path.splitext(name)[1] or ""
    fd, path = tempfile.mkstemp(suffix=ext)
    os.close(fd)
    with storage.open(name, "rb") as src, open(path, "wb") as dst:
        while True:
            chunk = src.read(1024 * 256)
            if not chunk:
                break
            dst.write(chunk)
    return path, True


def cleanupTempPath(path: str, is_temporary: bool) -> None:
    if is_temporary and path and os.path.isfile(path):
        try:
            os.remove(path)
        except OSError:
            pass
