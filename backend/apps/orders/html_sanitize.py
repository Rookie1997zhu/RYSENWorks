import re
from html.parser import HTMLParser


_ALLOWED_TAGS = {
    "p",
    "br",
    "strong",
    "b",
    "em",
    "i",
    "u",
    "s",
    "ul",
    "ol",
    "li",
    "h1",
    "h2",
    "h3",
    "blockquote",
    "pre",
    "code",
    "span",
    "div",
    "img",
    "a",
}

_ALLOWED_ATTRS = {
    "img": {"src", "alt", "width", "height"},
    "a": {"href", "title", "target", "rel"},
    "span": {"class"},
    "div": {"class"},
    "p": {"class"},
}


class _SanitizeParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self._out = []
        self._stack = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag not in _ALLOWED_TAGS:
            return
        allowed = _ALLOWED_ATTRS.get(tag, set())
        clean_attrs = []
        for key, value in attrs:
            key_l = key.lower()
            if key_l.startswith("on"):
                continue
            if key_l not in allowed:
                continue
            if value is None:
                continue
            if key_l in ("href", "src") and re.match(r"^\s*javascript:", value, re.I):
                continue
            clean_attrs.append((key_l, value))
        attr_str = "".join(f' {k}="{self._escape(v)}"' for k, v in clean_attrs)
        if tag == "br":
            self._out.append("<br>")
            return
        if tag == "img":
            self._out.append(f"<img{attr_str}>")
            return
        self._stack.append(tag)
        self._out.append(f"<{tag}{attr_str}>")

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in ("br", "img"):
            return
        if tag not in _ALLOWED_TAGS:
            return
        if self._stack and self._stack[-1] == tag:
            self._stack.pop()
            self._out.append(f"</{tag}>")

    def handle_data(self, data):
        self._out.append(self._escape(data))

    def handle_entityref(self, name):
        self._out.append(f"&{name};")

    def handle_charref(self, name):
        self._out.append(f"&#{name};")

    @staticmethod
    def _escape(text):
        return (
            str(text)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
        )

    def result(self):
        while self._stack:
            self._out.append(f"</{self._stack.pop()}>")
        return "".join(self._out)


def sanitize_html(raw):
    if not raw:
        return ""
    parser = _SanitizeParser()
    try:
        parser.feed(str(raw))
        parser.close()
    except Exception:
        return ""
    return parser.result()
