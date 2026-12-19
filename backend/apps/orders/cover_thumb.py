"""Generate and sync order list cover thumbnails via default_storage."""

from __future__ import annotations

import io
import logging
import os
from typing import BinaryIO

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage

from apps.orders.cover_image import extractFirstImageSrc
from apps.orders.rich_media_urls import (
    extractRichFilesObjectName,
    markOssObjectExists,
    toStableMediaPath,
)

logger = logging.getLogger(__name__)

COVER_MAX_EDGE = 480
COVER_JPEG_QUALITY = 82
COVER_SUFFIX = "_cover.jpg"


def buildCoverThumb(source: BinaryIO | bytes) -> bytes:
    """Resize image to max edge COVER_MAX_EDGE and return JPEG bytes."""
    from PIL import Image, ImageOps

    raw = source if isinstance(source, (bytes, bytearray)) else source.read()
    with Image.open(io.BytesIO(raw)) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        elif img.mode == "L":
            img = img.convert("RGB")
        img.thumbnail((COVER_MAX_EDGE, COVER_MAX_EDGE), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        img.save(out, format="JPEG", quality=COVER_JPEG_QUALITY, optimize=True)
        return out.getvalue()


def resolveLocalMediaName(src: str) -> str | None:
    """Return storage object name for on-site rich_files media; else None."""
    return extractRichFilesObjectName(src or "")


def coverThumbObjectName(original_name: str) -> str:
    name = (original_name or "").lstrip("/")
    root, _ext = os.path.splitext(name)
    if root.endswith("_cover"):
        return f"{root}.jpg"
    return f"{root}{COVER_SUFFIX}"


def saveCoverThumbForMediaName(original_name: str) -> str:
    """Read original from storage, write sibling *_cover.jpg, return stable path or \"\"."""
    name = (original_name or "").lstrip("/")
    if not name:
        return ""
    try:
        if not default_storage.exists(name):
            logger.warning("cover thumb: original missing name=%s", name)
            return ""
        with default_storage.open(name, "rb") as fh:
            jpeg = buildCoverThumb(fh)
    except Exception:
        logger.warning("cover thumb: read/build failed name=%s", name, exc_info=True)
        return ""

    thumb_name = coverThumbObjectName(name)
    try:
        if default_storage.exists(thumb_name):
            default_storage.delete(thumb_name)
        saved = default_storage.save(thumb_name, ContentFile(jpeg, name=os.path.basename(thumb_name)))
        markOssObjectExists(saved, True)
        return toStableMediaPath(saved)
    except Exception:
        logger.warning("cover thumb: save failed name=%s", thumb_name, exc_info=True)
        return ""


def syncOrderCoverThumb(order, *, save: bool = True) -> str:
    """Sync order.cover_thumb from first image in image_html. Returns stable path or \"\"."""
    src = extractFirstImageSrc(getattr(order, "image_html", "") or "")
    media_name = resolveLocalMediaName(src)
    thumb = ""
    if media_name:
        thumb = saveCoverThumbForMediaName(media_name) or ""
    if (order.cover_thumb or "") == thumb:
        return thumb
    order.cover_thumb = thumb
    if save and getattr(order, "pk", None):
        try:
            order.save(update_fields=["cover_thumb", "updated_at"])
        except Exception:
            logger.warning(
                "cover thumb: order save failed order_id=%s",
                getattr(order, "pk", None),
                exc_info=True,
            )
    return thumb
