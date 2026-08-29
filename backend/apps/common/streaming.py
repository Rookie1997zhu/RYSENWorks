import os
import re
from collections.abc import Callable
from datetime import datetime
from typing import BinaryIO

from django.http import FileResponse, Http404, HttpResponse, HttpResponseNotModified
from django.utils.http import http_date, parse_http_date

CHUNK_SIZE = 1024 * 256
DEFAULT_CACHE_MAX_AGE = 3600


def _parse_range_header(range_header: str, file_size: int) -> tuple[int, int] | None:
    if not range_header or not range_header.startswith("bytes="):
        return None
    part = range_header.split("=", 1)[1].strip()
    if "," in part:
        return None
    start_str, _, end_str = part.partition("-")
    try:
        if start_str and end_str:
            start = int(start_str)
            end = int(end_str)
        elif start_str:
            start = int(start_str)
            end = file_size - 1
        elif end_str:
            suffix = int(end_str)
            start = max(file_size - suffix, 0)
            end = file_size - 1
        else:
            return None
    except ValueError:
        return None
    if start < 0 or end < start or start >= file_size:
        return None
    end = min(end, file_size - 1)
    return start, end


def build_content_disposition(filename: str, inline: bool) -> str:
    safe_name = re.sub(r"[^\w\s.\-()]+", "_", filename or "download").strip() or "download"
    disposition = "inline" if inline else "attachment"
    return f'{disposition}; filename="{safe_name}"'


def _iter_chunks(file_obj, length: int | None = None):
    remaining = length if length is not None else None
    while True:
        to_read = CHUNK_SIZE if remaining is None else min(CHUNK_SIZE, remaining)
        if to_read <= 0:
            break
        chunk = file_obj.read(to_read)
        if not chunk:
            break
        if remaining is not None:
            remaining -= len(chunk)
        yield chunk


def streamFileResponse(
    request,
    *,
    file_size: int,
    open_full: Callable[[], BinaryIO],
    open_range: Callable[[int, int], BinaryIO],
    content_type: str,
    filename: str,
    inline: bool = False,
    etag_key: str = "",
    last_modified: datetime | None = None,
    cache_max_age: int = DEFAULT_CACHE_MAX_AGE,
) -> HttpResponse:
    range_header = request.META.get("HTTP_RANGE", "")
    byte_range = _parse_range_header(range_header, file_size)

    etag = f'"{etag_key or f"{file_size}-{filename}"}"'
    if_none_match = request.META.get("HTTP_IF_NONE_MATCH")
    if if_none_match == etag:
        return HttpResponseNotModified()

    if last_modified is not None:
        if_modified_since = request.META.get("HTTP_IF_MODIFIED_SINCE")
        if if_modified_since:
            try:
                since = parse_http_date(if_modified_since)
                if int(last_modified.timestamp()) <= since:
                    return HttpResponseNotModified()
            except (ValueError, OverflowError, OSError):
                pass

    def apply_common_headers(response: HttpResponse) -> None:
        response["Accept-Ranges"] = "bytes"
        response["Content-Disposition"] = build_content_disposition(filename, inline)
        response["ETag"] = etag
        response["Cache-Control"] = f"private, max-age={int(cache_max_age)}"
        if last_modified is not None:
            response["Last-Modified"] = http_date(last_modified.timestamp())
        if inline:
            # 预览需同域 iframe 嵌入；显式 SAMEORIGIN 避免被 XFrameOptionsMiddleware 默认 DENY 拦截
            response["X-Frame-Options"] = "SAMEORIGIN"

    if byte_range is None:
        file_obj = open_full()
        response = FileResponse(
            file_obj,
            content_type=content_type,
            as_attachment=not inline,
            filename=filename,
        )
        response["Content-Length"] = str(file_size)
        apply_common_headers(response)
        return response

    start, end = byte_range
    length = end - start + 1
    range_obj = open_range(start, end)

    def iterator():
        try:
            yield from _iter_chunks(range_obj, length)
        finally:
            close = getattr(range_obj, "close", None)
            if callable(close):
                close()

    response = HttpResponse(iterator(), status=206, content_type=content_type)
    response["Content-Length"] = str(length)
    response["Content-Range"] = f"bytes {start}-{end}/{file_size}"
    apply_common_headers(response)
    return response


def openStorageFile(path: str):
    if not path or not os.path.isfile(path):
        raise Http404
    return open(path, "rb"), os.path.getsize(path)


def resolveFieldSource(file_field):
    """Resolve a FieldFile into (file_size, open_full, open_range, last_modified).

    open_full / open_range are callables so OSS Range requests only fetch the needed bytes.
    """
    if not file_field or not getattr(file_field, "name", None):
        raise Http404

    storage = file_field.storage
    name = file_field.name

    try:
        if hasattr(storage, "path"):
            local_path = storage.path(name)
            if os.path.isfile(local_path):
                file_size = os.path.getsize(local_path)
                mtime = datetime.fromtimestamp(os.path.getmtime(local_path))

                def open_full():
                    return open(local_path, "rb")

                def open_range(start: int, end: int):
                    fh = open(local_path, "rb")
                    fh.seek(start)
                    return _BoundedReader(fh, end - start + 1)

                return file_size, open_full, open_range, mtime
    except (NotImplementedError, ValueError):
        pass

    from apps.common.oss_storage import AliyunOSSStorage

    if isinstance(storage, AliyunOSSStorage):
        exists, file_size = storage.statObject(name)
        if not exists:
            raise Http404
        try:
            last_modified = storage.get_modified_time(name)
        except Exception:
            last_modified = None

        def open_full():
            return storage.open(name, "rb")

        def open_range(start: int, end: int):
            return storage.openRange(name, start, end)

        return file_size, open_full, open_range, last_modified

    if not storage.exists(name):
        raise Http404
    file_size = storage.size(name)

    def open_full():
        return storage.open(name, "rb")

    def open_range(start: int, end: int):
        fh = storage.open(name, "rb")
        fh.seek(start)
        return _BoundedReader(fh, end - start + 1)

    return file_size, open_full, open_range, None


def openFieldFile(file_field):
    """Backward-compatible helper: open whole file immediately."""
    file_size, open_full, _open_range, _mtime = resolveFieldSource(file_field)
    return open_full(), file_size


class _BoundedReader:
    """Wrap a file-like object and stop after reading `remaining` bytes."""

    def __init__(self, fh, remaining: int):
        self._fh = fh
        self._remaining = remaining

    def read(self, size: int = -1):
        if self._remaining <= 0:
            return b""
        if size is None or size < 0:
            size = self._remaining
        chunk = self._fh.read(min(size, self._remaining))
        self._remaining -= len(chunk)
        return chunk

    def close(self):
        close = getattr(self._fh, "close", None)
        if callable(close):
            close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
