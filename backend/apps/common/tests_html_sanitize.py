import re
from datetime import date
from html.parser import HTMLParser

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.common.html_sanitize import sanitize_html
from apps.orders.models import Order, StageComment
from apps.orders.rich_media_urls import normalizeRichMediaHtml, resignRichMediaHtml

User = get_user_model()

ATTACKS = [
    "<img src=x onerror=alert(1)>",
    "<img/src=x/onerror=alert(1)>",
    '<img src="x" onerror="alert(1)">',
    "<svg onload=alert(1)></svg>",
    "<svg><animate onbegin=alert(1) attributeName=x></svg>",
    "<iframe srcdoc='<script>alert(1)</script>'></iframe>",
    "<script>alert(1)",
    "<scr<script></script>ipt>alert(1)</script>",
    '<a href="javascript:alert(1)">a</a>',
    '<a href="JaVaScRiPt:alert(1)">a</a>',
    '<a href="&#106;avascript:alert(1)">a</a>',
    '<a href="java\tscript:alert(1)">a</a>',
    '<a href="java&#x09;script:alert(1)">a</a>',
    '<a href=" data:text/html,<script>alert(1)</script>">a</a>',
    '<a href="vbscript:msgbox(1)">a</a>',
    '<p style="background:url(javascript:alert(1))">a</p>',
    '<div style="position:fixed;top:0;left:0">a</div>',
    "<form action=https://evil.example><input name=password></form>",
    "<style>@import 'https://evil.example/x.css';</style>",
    "<meta http-equiv=refresh content='0;url=https://evil.example'>",
    "<base href=https://evil.example/>",
    "<math><mtext><table><mglyph><style><img src=x onerror=alert(1)>",
    "<!--><img src=x onerror=alert(1)>-->",
    "<noscript><p title='</noscript><img src=x onerror=alert(1)>'></p>",
    "<object data=javascript:alert(1)></object>",
]

FORBIDDEN = (
    "onerror", "onload", "onbegin", "onclick", "<script", "<svg", "<iframe", "<form", "<input", "<style",
    "<meta", "<base", "<object", "<math", "javascript:", "vbscript:", "data:text", "position:", "url(",
)


def liveMarkup(out):
    """按浏览器的方式拆标签：只留标签名、属性名，以及会被执行的属性值。
    转义后的文字、引号里的普通属性值不算。"""
    seen = []

    class Collect(HTMLParser):
        def handle_starttag(self, tag, attrs):
            seen.append(f"<{tag}")
            for name, value in attrs:
                seen.append(name)
                if name == "style":
                    seen.append(value or "")
                elif name in ("href", "src", "action", "data"):
                    # 地址只看协议部分
                    compact = re.sub(r"[\x00-\x20]", "", value or "")
                    match = re.match(r"(javascript:|vbscript:|data:text)", compact, re.IGNORECASE)
                    seen.append(match.group(0) if match else "")

    Collect().feed(out)
    return " ".join(seen).lower()


class SanitizeAttackTests(SimpleTestCase):
    def test_attacks_leave_nothing_executable(self):
        for payload in ATTACKS:
            out = liveMarkup(sanitize_html(payload))
            for word in FORBIDDEN:
                self.assertNotIn(word, out, f"{payload!r} -> {out!r}")

    def test_text_that_looks_like_markup_stays_text(self):
        out = sanitize_html("<p>&lt;img src=x onerror=alert(1)&gt; 3 &lt; 5 &amp; 6</p>")
        self.assertEqual(out, "<p>&lt;img src=x onerror=alert(1)&gt; 3 &lt; 5 &amp; 6</p>")

    def test_attribute_values_cannot_break_out(self):
        out = sanitize_html('<img src="a.png" alt=\'"><script>alert(1)</script>\'>')
        self.assertNotIn("<script", out)
        self.assertEqual(out.count("<"), 1)


class SanitizeKeepsEditorMarkupTests(SimpleTestCase):
    def assertKept(self, html):
        self.assertEqual(sanitize_html(html), html)

    def test_text_formats_and_lists(self):
        self.assertKept("<p><strong>a</strong><em>b</em><u>c</u><s>d</s><br></p>")
        self.assertKept('<ol><li data-list="bullet">x</li><li data-list="ordered">y</li></ol>')
        self.assertKept('<h2>t</h2><blockquote>q</blockquote><pre>c\n  d</pre>')

    def test_links_images_and_mentions(self):
        self.assertKept('<a href="https://example.com/a?x=1&amp;y=2" rel="noopener noreferrer" target="_blank">l</a>')
        self.assertKept('<a href="/media/rich_files/1/a.pdf" rel="noopener noreferrer" target="_blank">f</a>')
        self.assertKept('<img src="/media/rich_files/1/a.png" style="width: 50%; height: auto;">')
        self.assertKept('<img src="https://oss.example/a.png?Expires=1&amp;Signature=z%2B" width="200">')
        self.assertKept('<span class="mention" data-mention-user-id="7" contenteditable="false">@张三</span>')

    def test_pasted_data_image_is_kept_but_not_data_links(self):
        self.assertKept('<img src="data:image/png;base64,iVBORw0KGgo=">')
        self.assertNotIn("data:", sanitize_html('<img src="data:image/svg+xml;base64,PHN2Zz4=">'))
        self.assertNotIn("data:", sanitize_html('<a href="data:image/png;base64,iVBOR">x</a>'))

    def test_blank_target_links_get_noopener(self):
        out = sanitize_html('<a href="https://example.com" target="_blank">l</a>')
        self.assertIn('rel="noopener noreferrer"', out)

    def test_unknown_tags_keep_their_text(self):
        self.assertEqual(sanitize_html("<font color=red><p>a</font></p>"), "<p>a</p>")

    def test_unclosed_tags_are_closed(self):
        self.assertEqual(sanitize_html("<div><p><strong>a"), "<div><p><strong>a</strong></p></div>")
        self.assertEqual(sanitize_html("a</div></p>b"), "ab")


class StoredContentTests(TestCase):
    """修复前已经存进库里的内容，读出来时也要是干净的。"""

    def test_read_path_cleans(self):
        out = resignRichMediaHtml("<p>a<img src=x onerror=alert(1)></p>", None)
        self.assertNotIn("onerror", out)
        self.assertNotIn("onerror", resignRichMediaHtml('<img src="x" onerror=alert(1)>', None))

    def test_media_rewrite_cannot_break_out_of_the_attribute(self):
        payload = '<img src="/media/rich_files/1/a%22%20onerror=%22alert(1)%22%20x.png">'
        for rewrite in (normalizeRichMediaHtml, lambda h: resignRichMediaHtml(h, None)):
            out = rewrite(sanitize_html(payload))
            self.assertNotRegex(out, r"\sonerror\s*=", out)

    def test_old_comment_and_order_image(self):
        admin = User.objects.create_user(username="xss_admin", password="x", role="admin")
        order = Order.objects.create(
            order_no="XSS-1", delivery_date=date(2026, 12, 31), created_by=admin, customer=Customer.objects.create(name="XssCo"), image_html="<img src=x onerror=alert(1)>"
        )
        StageComment.objects.create(order=order, stage="order", author=admin, content="<img src=x onerror=alert(2)>")
        client = APIClient()
        client.force_authenticate(admin)
        for url in (f"/api/orders/{order.id}/", f"/api/orders/{order.id}/stages/order/comments/"):
            res = client.get(url)
            self.assertEqual(res.status_code, 200, url)
            self.assertNotIn("onerror", res.content.decode(), url)
