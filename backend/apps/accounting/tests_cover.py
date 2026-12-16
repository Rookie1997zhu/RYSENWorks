import io

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from PIL import Image

from .tests_base import AccountingTestCase

URL = "/api/accounting/ledger/"


def _png():
    buf = io.BytesIO()
    Image.new("RGB", (1600, 1200), color=(30, 60, 90)).save(buf, format="PNG")
    return buf.getvalue()


class LedgerCoverTests(AccountingTestCase):
    def _cover(self, order_no):
        res = self.client.get(URL, {"year_from": 2026, "year_to": 2026})
        self.assertEqual(res.status_code, 200, res.data)
        rows = {r["order_no"]: r for g in res.data["data"]["groups"] for r in g["rows"]}
        return rows[order_no]["cover_image_url"]

    def test_uses_thumbnail_not_original(self):
        self.makeOrder(
            "C1",
            image_html='<p><img src="/media/rich_files/1/orig.png"></p>',
            cover_thumb="/media/rich_files/1/orig_cover.jpg",
        )
        url = self._cover("C1") or ""
        self.assertIn("_cover.jpg", url)
        self.assertNotIn("orig.png", url)

    def test_builds_missing_thumbnail_instead_of_showing_original(self):
        order = self.makeOrder("C2")
        name = f"rich_files/{order.pk}/big.png"
        default_storage.save(name, ContentFile(_png(), name="big.png"))
        order.image_html = f'<p><img src="/media/{name}"></p>'
        order.save(update_fields=["image_html", "updated_at"])

        url = self._cover("C2") or ""
        self.assertIn("_cover.jpg", url)
        self.assertNotIn("big.png", url)
        order.refresh_from_db()
        self.assertTrue(order.cover_thumb.endswith("_cover.jpg"))

    def test_external_original_is_not_shown(self):
        self.makeOrder("C3", image_html='<p><img src="https://cdn.example/huge.png"></p>')
        self.assertFalse(self._cover("C3"))
