import re

_IMG_SRC_RE = re.compile(
    r"""<img\b[^>]*?\bsrc\s*=\s*(?P<q>['"])(?P<src>.*?)(?P=q)""",
    re.IGNORECASE | re.DOTALL,
)


def extractFirstImageSrc(html: str) -> str:
    """Return the first <img src> from HTML, or empty string."""
    if not html:
        return ""
    match = _IMG_SRC_RE.search(html)
    if not match:
        return ""
    return (match.group("src") or "").strip()


def absolutizeMediaUrl(src: str, request=None) -> str:
    """Turn relative /media paths into absolute URLs when request is available."""
    src = (src or "").strip()
    if not src:
        return ""
    if src.startswith("http://") or src.startswith("https://") or src.startswith("data:"):
        return src
    if request is not None and src.startswith("/"):
        return request.build_absolute_uri(src)
    return src
