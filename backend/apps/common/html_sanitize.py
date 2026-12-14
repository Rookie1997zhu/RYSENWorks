"""富文本白名单清洗。

解析后按白名单重新拼一遍：输出里只有本模块自己写出的标签和转义过的文字，
不在名单里的标签、属性、链接协议一律丢掉。
"""

import html as html_lib
import re
from html.parser import HTMLParser

_VOID_TAGS = {"br", "img", "hr"}
_ALLOWED_TAGS = _VOID_TAGS | {
    "p", "div", "span", "strong", "b", "em", "i", "u", "s", "strike", "del", "sub", "sup", "a",
    "ul", "ol", "li", "blockquote", "pre", "code", "h1", "h2", "h3", "h4", "h5", "h6",
    "table", "thead", "tbody", "tfoot", "tr", "td", "th",
}
# 这些标签连里面的内容一起丢；其它不认识的标签只丢标签、留文字
_DROP_WITH_CONTENT = {
    "script", "style", "iframe", "object", "noscript", "noembed", "noframes", "template",
    "svg", "math", "textarea", "select", "title", "xmp", "plaintext",
}

_TAG_ATTRS = {
    "a": {"href", "target", "rel"},
    "img": {"src", "alt", "width", "height"},
    "span": {"data-mention-user-id", "contenteditable"},
    "li": {"data-list"},
    "div": {"data-language"},
    "pre": {"data-language"},
    "td": {"colspan", "rowspan"},
    "th": {"colspan", "rowspan"},
}
_GLOBAL_ATTRS = {"class", "style", "title"}

_VALUE_PATTERNS = {
    "target": r"_blank",
    "width": r"\d{1,4}%?",
    "height": r"\d{1,4}%?|auto",
    "data-mention-user-id": r"\d{1,12}",
    "contenteditable": r"false",
    "data-list": r"bullet|ordered|checked|unchecked",
    "data-language": r"[\w+#-]{1,30}",
    "colspan": r"\d{1,3}",
    "rowspan": r"\d{1,3}",
}

_LENGTH = r"\d{1,4}(\.\d{1,6})?(px|%|em|rem|pt)?|auto"
_COLOR = r"#[0-9a-f]{3,8}|rgba?\(\s*[\d.]+%?(\s*,\s*[\d.]+%?){2,3}\s*\)|[a-z]{3,20}"
_STYLE_PATTERNS = {
    "width": _LENGTH,
    "height": _LENGTH,
    "max-width": _LENGTH + r"|none",
    "text-align": r"left|right|center|justify",
    "color": _COLOR,
    "background-color": _COLOR,
}

_CLASS_RE = re.compile(r"ql-[\w-]+|mention|is-resizable-selected")
_SCHEME_RE = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.\-]*):")
_DATA_IMAGE_RE = re.compile(r"^data:image/(png|jpe?g|gif|webp);base64,[A-Za-z0-9+/=\s]*$", re.IGNORECASE)
_LINK_SCHEMES = {"http", "https", "mailto", "tel"}
_IMAGE_SCHEMES = {"http", "https"}


def _safeUrl(value: str, *, image: bool) -> bool:
    # 浏览器解析协议时会忽略控制字符和空白，判断前先去掉
    compact = re.sub(r"[\x00-\x20]", "", value)
    scheme = _SCHEME_RE.match(compact)
    if not scheme:
        return True
    if image and _DATA_IMAGE_RE.match(value):
        return True
    return scheme.group(1).lower() in (_IMAGE_SCHEMES if image else _LINK_SCHEMES)


def _cleanStyle(value: str) -> str:
    kept = []
    for declaration in value.split(";"):
        name, sep, raw = declaration.partition(":")
        name, raw = name.strip().lower(), raw.strip()
        pattern = _STYLE_PATTERNS.get(name)
        if sep and pattern and re.fullmatch(pattern, raw, re.IGNORECASE):
            kept.append(f"{name}: {raw};")
    return " ".join(kept)


def _cleanAttr(tag: str, name: str, value: str) -> str | None:
    if name not in _GLOBAL_ATTRS and name not in _TAG_ATTRS.get(tag, set()):
        return None
    if name in ("href", "src"):
        return value if _safeUrl(value, image=name == "src") else None
    if name == "style":
        return _cleanStyle(value) or None
    if name == "class":
        return " ".join(c for c in value.split() if _CLASS_RE.fullmatch(c)) or None
    pattern = _VALUE_PATTERNS.get(name)
    if pattern and not re.fullmatch(pattern, value, re.IGNORECASE):
        return None
    return value


class _Cleaner(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.open: list[str] = []
        self.skipping: list[str] = []

    def _write(self, tag, attrs):
        cleaned = {}
        for name, value in attrs:
            value = _cleanAttr(tag, name, value or "")
            if value is not None:
                cleaned.setdefault(name, value)
        if cleaned.get("target") == "_blank":
            cleaned["rel"] = "noopener noreferrer"
        rendered = "".join(f' {name}="{html_lib.escape(value)}"' for name, value in cleaned.items())
        self.parts.append(f"<{tag}{rendered}>")

    def handle_starttag(self, tag, attrs):
        if tag in _DROP_WITH_CONTENT:
            self.skipping.append(tag)
        elif not self.skipping and tag in _ALLOWED_TAGS:
            self._write(tag, attrs)
            if tag not in _VOID_TAGS:
                self.open.append(tag)

    def handle_startendtag(self, tag, attrs):
        if self.skipping or tag not in _ALLOWED_TAGS:
            return
        self._write(tag, attrs)
        if tag not in _VOID_TAGS:
            self.parts.append(f"</{tag}>")

    def handle_endtag(self, tag):
        if self.skipping:
            if tag == self.skipping[-1]:
                self.skipping.pop()
            return
        if tag not in self.open:
            return
        while self.open:
            closing = self.open.pop()
            self.parts.append(f"</{closing}>")
            if closing == tag:
                return

    def handle_data(self, data):
        if not self.skipping:
            self.parts.append(html_lib.escape(data, quote=False).replace("\xa0", "&nbsp;"))

    def result(self) -> str:
        return "".join(self.parts + [f"</{tag}>" for tag in reversed(self.open)])


def sanitize_html(html: str) -> str:
    if not html:
        return ""
    text = str(html)
    cleaner = _Cleaner()
    try:
        cleaner.feed(text)
        cleaner.close()
    except Exception:
        # 解析不了的内容整段按文字处理
        return html_lib.escape(text, quote=False).strip()
    return cleaner.result().strip()


def html_has_content(html: str) -> bool:
    if not html:
        return False
    stripped = html_lib.unescape(re.sub(r"<[^>]+>", "", html))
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
