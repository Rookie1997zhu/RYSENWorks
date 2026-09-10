from unittest.mock import MagicMock, patch

from django.core.cache import cache
from django.test import RequestFactory, SimpleTestCase, override_settings

from apps.orders.cover_image import extractFirstImageSrc
from apps.orders.rich_media_urls import (
    extractRichFilesObjectName,
    normalizeRichMediaHtml,
    resignMediaSrc,
    resignRichMediaHtml,
    toStableMediaPath,
)
from apps.orders.views import _save_rich_upload


# 对象存在性带共享缓存，测试用本地缓存隔离，避免读写真实 Redis
@override_settings(
    CACHES={
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "rich-media-tests",
        }
    }
)
class RichMediaUrlHelperTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
    def test_extract_from_oss_signed_url(self):
        url = (
            "https://rysenworks-erp-media.oss-cn-hongkong.aliyuncs.com/"
            "rich_files%2F35%2F4f585252338e46a1bbd879d7da21e5e5.png"
            "?OSSAccessKeyId=AKIA&Expires=1&Signature=abc%3D"
        )
        self.assertEqual(
            extractRichFilesObjectName(url),
            "rich_files/35/4f585252338e46a1bbd879d7da21e5e5.png",
        )

    def test_extract_from_site_media_with_entities(self):
        url = (
            "https://www.rysenworks.com/media/rich_files/35/abc.png"
            "?OSSAccessKeyId=x&amp;Expires=1&amp;Signature=y"
        )
        self.assertEqual(extractRichFilesObjectName(url), "rich_files/35/abc.png")

    def test_extract_ignores_external(self):
        self.assertIsNone(extractRichFilesObjectName("https://cdn.example/a.png"))

    def test_normalize_strips_signature_and_selection(self):
        html = (
            '<p><img src="https://bucket.oss-cn-hongkong.aliyuncs.com/'
            "rich_files%2F35%2Fabc.png?response-content-disposition=inline"
            '&amp;OSSAccessKeyId=AK&amp;Expires=1&amp;Signature=sig" '
            'style="width: 100%;" class="is-resizable-selected"></p>'
        )
        out = normalizeRichMediaHtml(html)
        self.assertIn('src="/media/rich_files/35/abc.png"', out)
        self.assertNotIn("OSSAccessKeyId", out)
        self.assertNotIn("is-resizable-selected", out)
        self.assertEqual(extractFirstImageSrc(out), "/media/rich_files/35/abc.png")

    def test_normalize_leaves_external_images(self):
        html = '<p><img src="https://cdn.example/a.png"></p>'
        self.assertEqual(normalizeRichMediaHtml(html), html)

    @override_settings(MEDIA_URL="/media/")
    def test_to_stable_path(self):
        self.assertEqual(toStableMediaPath("rich_files/1/a.png"), "/media/rich_files/1/a.png")

    def test_resign_html_uses_fresh_url(self):
        html = '<p><img src="/media/rich_files/35/abc.png"></p>'
        fake_storage = MagicMock()
        fake_storage.exists.return_value = True
        fake_storage.generateSignedUrl.return_value = (
            "https://oss.example/rich_files/35/abc.png?Signature=new"
        )

        with (
            patch("apps.common.oss_storage.isOssStorage", return_value=True),
            patch("django.core.files.storage.default_storage", fake_storage),
            patch.dict("apps.orders.rich_media_urls._OSS_EXISTS_CACHE", {}, clear=True),
        ):
            out = resignRichMediaHtml(html)
        self.assertIn("Signature=new", out)
        self.assertNotIn("/media/rich_files/35/abc.png", out)
        fake_storage.generateSignedUrl.assert_called_with("rich_files/35/abc.png")

    def test_resign_falls_back_when_missing_on_oss(self):
        request = RequestFactory().get("/")
        fake_storage = MagicMock()
        fake_storage.exists.return_value = False
        with (
            patch("apps.common.oss_storage.isOssStorage", return_value=True),
            patch("django.core.files.storage.default_storage", fake_storage),
            patch.dict("apps.orders.rich_media_urls._OSS_EXISTS_CACHE", {}, clear=True),
        ):
            url = resignMediaSrc("/media/rich_files/27/local.png", request)
        self.assertTrue(url.endswith("/media/rich_files/27/local.png"))
        fake_storage.generateSignedUrl.assert_not_called()

    def test_resign_cover_from_expired_html(self):
        html = (
            '<p><img src="https://bucket.oss-cn-hongkong.aliyuncs.com/'
            "rich_files%2F35%2Fabc.png?OSSAccessKeyId=AK&amp;Expires=1"
            '&amp;Signature=old"></p>'
        )
        src = extractFirstImageSrc(html)
        fake_storage = MagicMock()
        fake_storage.exists.return_value = True
        fake_storage.generateSignedUrl.return_value = (
            "https://oss.example/rich_files/35/abc.png?Signature=fresh"
        )
        with (
            patch("apps.common.oss_storage.isOssStorage", return_value=True),
            patch("django.core.files.storage.default_storage", fake_storage),
            patch.dict("apps.orders.rich_media_urls._OSS_EXISTS_CACHE", {}, clear=True),
        ):
            cover = resignMediaSrc(src)
        self.assertEqual(cover, "https://oss.example/rich_files/35/abc.png?Signature=fresh")
        self.assertNotIn("&amp;", cover)

    def test_save_rich_upload_returns_signed_url_when_oss(self):
        upload = MagicMock()
        upload.name = "photo.png"
        request = RequestFactory().post("/api/orders/35/rich-media/")
        request.META["HTTP_HOST"] = "www.rysenworks.com"
        fake_storage = MagicMock()
        fake_storage.save.return_value = "rich_files/35/deadbeef.png"
        fake_storage.exists.return_value = True
        fake_storage.generateSignedUrl.return_value = (
            "https://oss.example/rich_files/35/deadbeef.png?Signature=upload"
        )
        with (
            patch("apps.orders.views.default_storage", fake_storage),
            patch("apps.common.oss_storage.isOssStorage", return_value=True),
            patch("django.core.files.storage.default_storage", fake_storage),
            patch.dict("apps.orders.rich_media_urls._OSS_EXISTS_CACHE", {}, clear=True),
        ):
            url = _save_rich_upload(request, 35, upload)
            from apps.orders.rich_media_urls import _OSS_EXISTS_CACHE

            self.assertTrue(_OSS_EXISTS_CACHE.get("rich_files/35/deadbeef.png"))
            normalized = normalizeRichMediaHtml(f'<img src="{url}">')
        self.assertIn("Signature=upload", url)
        self.assertIn('src="/media/rich_files/35/deadbeef.png"', normalized)
        self.assertNotIn("Signature", normalized)
        fake_storage.url.assert_not_called()
        fake_storage.generateSignedUrl.assert_called_with("rich_files/35/deadbeef.png")

    def test_save_rich_upload_returns_stable_path_without_oss(self):
        upload = MagicMock()
        upload.name = "photo.png"
        request = RequestFactory().post("/api/orders/35/rich-media/")
        request.META["HTTP_HOST"] = "www.rysenworks.com"
        with (
            patch("apps.orders.views.default_storage") as storage,
            patch("apps.common.oss_storage.isOssStorage", return_value=False),
            patch.dict("apps.orders.rich_media_urls._OSS_EXISTS_CACHE", {}, clear=True),
        ):
            storage.save.return_value = "rich_files/35/deadbeef.png"
            url = _save_rich_upload(request, 35, upload)
        self.assertIn("/media/rich_files/35/deadbeef.png", url)
        self.assertNotIn("OSSAccessKeyId", url)
        self.assertNotIn("Signature", url)
        storage.url.assert_not_called()
        storage.generateSignedUrl.assert_not_called()
