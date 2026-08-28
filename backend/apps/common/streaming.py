import os
import re
from typing import BinaryIO

from django.http import FileResponse, Http404, HttpResponse, HttpResponseNotModified
from django.utils.http import http_date, parse_http_date

CHUNK_SIZE = 1024 * 256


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


def streamFileResponse(
    request,
    file_obj: BinaryIO,
    *,
    file_size: int,
    content_type: str,
    filename: str,
    inline: bool = False,
) -> HttpResponse:
    range_header = request.META.get("HTTP_RANGE", "")
    byte_range = _parse_range_header(range_header, file_size)

    if_none_match = request.META.get("HTTP_IF_NONE_MATCH")
    if if_none_match == f'"{file_size}-{filename}"':
        return HttpResponseNotModified()

    if byte_range is None:
        response = FileResponse(file_obj, content_type=content_type, as_attachment=not inline, filename=filename)
        response["Content-Length"] = str(file_size)
        response["Accept-Ranges"] = "bytes"
        response["Content-Disposition"] = build_content_disposition(filename, inline)
        response["ETag"] = f'"{file_size}-{filename}"'
        # 预览需同域 iframe 嵌入；显式 SAMEORIGIN 避免被 XFrameOptionsMiddleware 默认 DENY 拦截
        if inline:
            response["X-Frame-Options"] = "SAMEORIGIN"
        return response

    start, end = byte_range
    length = end - start + 1
    file_obj.seek(start)

    def iterator():
        remaining = length
        while remaining > 0:
            chunk = file_obj.read(min(CHUNK_SIZE, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk

    response = HttpResponse(iterator(), status=206, content_type=content_type)
    response["Content-Length"] = str(length)
    response["Content-Range"] = f"bytes {start}-{end}/{file_size}"
    response["Accept-Ranges"] = "bytes"
    response["Content-Disposition"] = build_content_disposition(filename, inline)
    if inline:
        response["X-Frame-Options"] = "SAMEORIGIN"
    return response


def openStorageFile(path: str):
    if not path or not os.path.isfile(path):
        raise Http404
    return open(path, "rb"), os.path.getsize(path)


def openFieldFile(file_field):
    """Open a Django FieldFile from local disk or remote storage."""
    if not file_field or not getattr(file_field, "name", None):
        raise Http404
    storage = file_field.storage
    name = file_field.name
    try:
        if hasattr(storage, "path"):
            local_path = storage.path(name)
            if os.path.isfile(local_path):
                return open(local_path, "rb"), os.path.getsize(local_path)
    except (NotImplementedError, ValueError):
        pass
    if not storage.exists(name):
        raise Http404
    return storage.open(name, "rb"), storage.size(name)
