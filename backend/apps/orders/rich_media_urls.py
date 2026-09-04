"""Stable /media/rich_files paths for HTML embedding; resign on read when OSS is on."""

from __future__ import annotations

import html as html_lib
import re
from urllib.parse import unquote, urlparse

from django.conf import settings

from apps.orders.cover_image import absolutizeMediaUrl

_RICH_FILES_MARKER = "rich_files/"

# src="..." or href='...' (captures opening quote in prefix)
_ATTR_URL_RE = re.compile(
    r"""(?P<prefix>\b(?:src|href)\s*=\s*(?P<q>['"]))(?P<url>.*?)(?P=q)""",
    re.IGNORECASE | re.DOTALL,
)

_CLASS_ATTR_RE = re.compile(
    r"""\sclass=(?P<q>['"])(?P<val>.*?)(?P=q)""",
    re.IGNORECASE | re.DOTALL,
)

# Avoid repeated OSS HEAD on order list cover resign within a worker process.
_OSS_EXISTS_CACHE: dict[str, bool] = {}


def _ossObjectExists(storage, name: str) -> bool:
    cached = _OSS_EXISTS_CACHE.get(name)
    if cached is not None:
        return cached
    try:
        found = bool(storage.exists(name))
    except Exception:
        found = False
    _OSS_EXISTS_CACHE[name] = found
    return found


def markOssObjectExists(name: str, exists: bool = True) -> None:
    """Update process-local OSS exists cache after a known put/delete."""
    key = (name or "").lstrip("/")
    if not key:
        return
    _OSS_EXISTS_CACHE[key] = bool(exists)


def _mediaUrlPrefix() -> str:
    return (getattr(settings, "MEDIA_URL", "/media/") or "/media/").rstrip("/") + "/"


def toStableMediaPath(object_name: str) -> str:
    name = (object_name or "").lstrip("/")
    return f"{_mediaUrlPrefix()}{name}"


def extractRichFilesObjectName(url: str) -> str | None:
    """Extract `rich_files/...` object key from site or OSS URLs (signed or not)."""
    raw = html_lib.unescape((url or "").strip())
    if not raw or raw.startswith("data:"):
        return None

    parsed = urlparse(raw)
    # OSS signed URLs often encode slashes as %2F in the path
    path = unquote(parsed.path or "")

    marker = path.find(_RICH_FILES_MARKER)
    if marker < 0:
        # Path-only or relative without leading slash
        candidate = unquote(raw.split("?", 1)[0].split("#", 1)[0])
        marker = candidate.find(_RICH_FILES_MARKER)
        if marker < 0:
            return None
        path = candidate

    name = path[marker:].lstrip("/")
    if not name.startswith(_RICH_FILES_MARKER):
        return None
    # Drop accidental trailing junk
    name = name.split("?", 1)[0].split("#", 1)[0]
    if ".." in name or name.count("/") < 2:
        return None
    return name


def _stripResizableSelected(html: str) -> str:
    def _class_repl(match: re.Match) -> str:
        q = match.group("q")
        classes = [c for c in (match.group("val") or "").split() if c != "is-resizable-selected"]
        if not classes:
            return ""
        return f" class={q}{' '.join(classes)}{q}"

    return _CLASS_ATTR_RE.sub(_class_repl, html)


def normalizeRichMediaHtml(html: str) -> str:
    """Persist-friendly HTML: rich_files URLs become /media/rich_files/... without signatures."""
    if not html:
        return ""
    text = _stripResizableSelected(str(html))

    def _repl(match: re.Match) -> str:
        url = match.group("url")
        name = extractRichFilesObjectName(url)
        if not name:
            return match.group(0)
        stable = toStableMediaPath(name)
        return f"{match.group('prefix')}{stable}{match.group('q')}"

    return _ATTR_URL_RE.sub(_repl, text)


def resignMediaSrc(src: str, request=None) -> str:
    """Turn a rich_files src into a fresh OSS signed URL (or absolute /media URL locally)."""
    name = extractRichFilesObjectName(src)
    if not name:
        return absolutizeMediaUrl(html_lib.unescape((src or "").strip()), request)

    from django.core.files.storage import default_storage

    from apps.common.oss_storage import isOssStorage

    if isOssStorage() and hasattr(default_storage, "generateSignedUrl"):
        if _ossObjectExists(default_storage, name):
            return default_storage.generateSignedUrl(name)
    return absolutizeMediaUrl(toStableMediaPath(name), request)


def resignRichMediaHtml(html: str, request=None) -> str:
    """Replace embedded rich_files URLs with freshly signed (or absolutized) URLs for clients."""
    if not html:
        return ""

    def _repl(match: re.Match) -> str:
        url = match.group("url")
        name = extractRichFilesObjectName(url)
        if not name:
            return match.group(0)
        fresh = resignMediaSrc(toStableMediaPath(name), request)
        return f"{match.group('prefix')}{fresh}{match.group('q')}"

    return _ATTR_URL_RE.sub(_repl, str(html))
