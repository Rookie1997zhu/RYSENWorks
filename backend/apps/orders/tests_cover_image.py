from django.test import SimpleTestCase, RequestFactory

from apps.orders.cover_image import absolutizeMediaUrl, extractFirstImageSrc


class CoverImageExtractTests(SimpleTestCase):
    def test_extract_first_of_many(self):
        html = (
            '<p>x</p><img src="https://cdn.example/a.png" width="100%">'
            '<img src="https://cdn.example/b.png">'
        )
        self.assertEqual(extractFirstImageSrc(html), "https://cdn.example/a.png")

    def test_extract_empty(self):
        self.assertEqual(extractFirstImageSrc(""), "")
        self.assertEqual(extractFirstImageSrc("<p>no image</p>"), "")

    def test_absolutize_relative(self):
        request = RequestFactory().get("/")
        url = absolutizeMediaUrl("/media/rich_files/1/a.png", request)
        self.assertTrue(url.endswith("/media/rich_files/1/a.png"))
        self.assertTrue(url.startswith("http"))
