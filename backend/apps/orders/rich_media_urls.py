"""Stable /media/rich_files paths for HTML embedding; resign on read when OSS is on."""

from __future__ import annotations

import html as html_lib
import logging
import re
from collections import OrderedDict
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from urllib.parse import unquote, urlparse

from django.conf import settings
from django.core.cache import cache

from apps.common.html_sanitize import sanitize_html
from apps.orders.cover_image import absolutizeMediaUrl, extractFirstImageSrc

logger = logging.getLogger(__name__)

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

# 对象存在性两级缓存：L1 进程内（快、有界），L2 Django cache（跨 worker、跨重启共享）。
# 没有缓存时每个封面图都要一次跨境 OSS HEAD，列表页会被放大成串行往返。
_OSS_EXISTS_CACHE_PREFIX = "oss_exists:"
_OSS_EXISTS_L1_MAX = 2000
_OSS_EXISTS_PREFETCH_WORKERS = 8

_OSS_EXISTS_CACHE: OrderedDict[str, bool] = OrderedDict()
_OSS_EXISTS_LOCK = Lock()


def _ossExistsCacheKey(name: str) -> str:
    return f"{_OSS_EXISTS_CACHE_PREFIX}{name}"


def _readLocalExists(name: str) -> bool | None:
    with _OSS_EXISTS_LOCK:
        if name not in _OSS_EXISTS_CACHE:
            return None
        _OSS_EXISTS_CACHE.move_to_end(name)
        return _OSS_EXISTS_CACHE[name]


def _writeLocalExists(name: str, found: bool) -> None:
    with _OSS_EXISTS_LOCK:
        _OSS_EXISTS_CACHE[name] = found
        _OSS_EXISTS_CACHE.move_to_end(name)
        while len(_OSS_EXISTS_CACHE) > _OSS_EXISTS_L1_MAX:
            _OSS_EXISTS_CACHE.popitem(last=False)


def _readCachedExists(name: str) -> bool | None:
    """查 L1 再查 L2；返回 None 表示两级均未命中，需要真实探测。"""
    cached = _readLocalExists(name)
    if cached is not None:
        return cached
    try:
        shared = cache.get(_ossExistsCacheKey(name))
    except Exception:
        logger.warning("oss exists cache read failed name=%s", name, exc_info=True)
        return None
    if shared is None:
        return None
    found = bool(shared)
    _writeLocalExists(name, found)
    return found


def _storeExists(name: str, found: bool) -> None:
    """写入两级缓存；命中为真长期有效，为假则短期重试，兼顾新上传对象。"""
    _writeLocalExists(name, found)
    ttl = (
        int(getattr(settings, "OSS_EXISTS_CACHE_TTL", 7 * 24 * 3600))
        if found
        else int(getattr(settings, "OSS_EXISTS_MISS_CACHE_TTL", 3600))
    )
    try:
        cache.set(_ossExistsCacheKey(name), 1 if found else 0, timeout=ttl)
    except Exception:
        logger.warning("oss exists cache write failed name=%s", name, exc_info=True)


def _probeOssObject(storage, name: str) -> bool:
    try:
        return bool(storage.exists(name))
    except Exception:
        logger.warning("oss exists probe failed name=%s", name, exc_info=True)
        return False


def _ossObjectExists(storage, name: str) -> bool:
    cached = _readCachedExists(name)
    if cached is not None:
        return cached
    found = _probeOssObject(storage, name)
    _storeExists(name, found)
    return found


def markOssObjectExists(name: str, exists: bool = True) -> None:
    """Update shared + process-local OSS exists cache after a known put/delete."""
    key = (name or "").lstrip("/")
    if not key:
        return
    _storeExists(key, bool(exists))


def prefetchOssExistence(names: Iterable[str]) -> None:
    """并发预热对象存在性，避免逐行串行 HEAD；仅探测两级缓存都未命中的对象。"""
    unique = [name for name in dict.fromkeys(names) if name]
    if not unique:
        return

    from django.core.files.storage import default_storage

    from apps.common.oss_storage import isOssStorage

    if not isOssStorage() or not hasattr(default_storage, "generateSignedUrl"):
        return

    pending = [name for name in unique if _readCachedExists(name) is None]
    if not pending:
        return

    workers = min(_OSS_EXISTS_PREFETCH_WORKERS, len(pending))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = pool.map(lambda name: _probeOssObject(default_storage, name), pending)
        for name, found in zip(pending, results):
            _storeExists(name, found)


def prefetchCoverImageExistence(orders: Iterable) -> None:
    """列表场景预热：优先缩略图对象名，否则首张封面原图。"""
    names = []
    for order in orders or []:
        thumb = (getattr(order, "cover_thumb", "") or "").strip()
        name = extractRichFilesObjectName(thumb) if thumb else None
        if not name:
            src = extractFirstImageSrc(getattr(order, "image_html", "") or "")
            name = extractRichFilesObjectName(src)
        if name:
            names.append(name)
    prefetchOssExistence(names)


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

    # 改写地址时用的是解码后的对象名，必须在改写之后再清洗
    return sanitize_html(_ATTR_URL_RE.sub(_repl, text))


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

    # 读出时也清洗一遍：以前存进库里的内容同样要干净
    return sanitize_html(_ATTR_URL_RE.sub(_repl, str(html)))
