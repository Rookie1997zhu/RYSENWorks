import io
from datetime import date

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import TestCase
from PIL import Image

from apps.catalog.models import Customer
from apps.orders.cover_thumb import (
    buildCoverThumb,
    resolveLocalMediaName,
    syncOrderCoverThumb,
)
from apps.orders.models import Order
from apps.orders.rich_media_urls import extractRichFilesObjectName
from apps.orders.serializers import OrderListSerializer


User = get_user_model()


def _png_bytes(width=800, height=600, color=(20, 40, 60)):
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color=color).save(buf, format="PNG")
    return buf.getvalue()


class CoverThumbTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="cover-thumb-u", password="x")
        self.customer = Customer.objects.create(name="C-Thumb")
        self.order = Order.objects.create(
            order_no="TH-001",
            name="thumb order",
            customer=self.customer,
            delivery_date=date(2030, 1, 1),
            created_by=self.user,
        )

    def test_build_cover_thumb_resizes(self):
        raw = _png_bytes(900, 600)
        out = buildCoverThumb(raw)
        with Image.open(io.BytesIO(out)) as img:
            self.assertEqual(img.format, "JPEG")
            self.assertLessEqual(max(img.size), 480)

    def test_resolve_local_media_name(self):
        self.assertEqual(
            resolveLocalMediaName("/media/rich_files/12/abc.png"),
            "rich_files/12/abc.png",
        )
        self.assertIsNone(resolveLocalMediaName("https://cdn.example/a.png"))
        self.assertIsNone(resolveLocalMediaName(""))

    def test_sync_external_clears_thumb(self):
        self.order.image_html = '<p><img src="https://cdn.example/far.png"></p>'
        self.order.cover_thumb = "/media/rich_files/1/old_cover.jpg"
        self.order.save(update_fields=["image_html", "cover_thumb", "updated_at"])
        thumb = syncOrderCoverThumb(self.order)
        self.assertEqual(thumb, "")
        self.order.refresh_from_db()
        self.assertEqual(self.order.cover_thumb, "")

    def test_sync_local_writes_thumb_and_list_prefers_it(self):
        name = f"rich_files/{self.order.pk}/orig.png"
        default_storage.save(name, ContentFile(_png_bytes(), name="orig.png"))
        self.order.image_html = f'<p><img src="/media/{name}"></p>'
        self.order.save(update_fields=["image_html", "updated_at"])

        thumb = syncOrderCoverThumb(self.order)
        self.assertTrue(thumb.endswith("_cover.jpg"))
        self.order.refresh_from_db()
        self.assertEqual(self.order.cover_thumb, thumb)
        obj_name = extractRichFilesObjectName(thumb)
        self.assertTrue(obj_name)
        self.assertTrue(default_storage.exists(obj_name))

        ser = OrderListSerializer(context={"request": None})
        url = ser.get_cover_image_url(self.order)
        self.assertIn("_cover.jpg", url or "")
        self.assertNotIn("orig.png", url or "")

    def test_list_empty_cover(self):
        ser = OrderListSerializer(context={"request": None})
        self.assertEqual(ser.get_cover_image_url(self.order), "")
