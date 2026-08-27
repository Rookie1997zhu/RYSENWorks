import re

_SCRIPT_RE = re.compile(r"<\s*script\b[^>]*>.*?<\s*/\s*script\s*>", re.IGNORECASE | re.DOTALL)
_ON_ATTR_RE = re.compile(r"\s+on[a-z]+\s*=\s*(['\"]).*?\1", re.IGNORECASE | re.DOTALL)
_JAVASCRIPT_HREF_RE = re.compile(r"javascript\s*:", re.IGNORECASE)


def sanitize_html(html: str) -> str:
    if not html:
        return ""
    text = str(html)
    text = _SCRIPT_RE.sub("", text)
    text = _ON_ATTR_RE.sub("", text)
    text = _JAVASCRIPT_HREF_RE.sub("", text)
    return text.strip()


def html_has_content(html: str) -> bool:
    if not html:
        return False
    stripped = re.sub(r"<[^>]+>", "", html)
    if stripped.strip():
        return True
    if re.search(r"<img\b", html, re.IGNORECASE):
        return True
    if re.search(r"<a\b", html, re.IGNORECASE):
        return True
    return False


def strip_html_to_text(html: str) -> str:
    if not html:
        return ""
    text = re.sub(r"<[^>]+>", " ", str(html))
    text = re.sub(r"\s+", " ", text)
    return text.strip()
