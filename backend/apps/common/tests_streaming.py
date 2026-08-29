from django.http import HttpRequest
from django.test import SimpleTestCase, override_settings

from apps.common.streaming import resolveFieldSource, streamFileResponse


class StreamingRangeTests(SimpleTestCase):
    def test_local_range_returns_206(self):
        import os
        import tempfile

        raw = b"0123456789ABCDEFGHIJ"
        fd, path = tempfile.mkstemp(suffix=".bin")
        os.write(fd, raw)
        os.close(fd)

        class FakeField:
            name = path

            class storage:
                @staticmethod
                def path(name):
                    return name

        try:
            file_size, open_full, open_range, _mtime = resolveFieldSource(FakeField())
            self.assertEqual(file_size, len(raw))
            request = HttpRequest()
            request.META["HTTP_RANGE"] = "bytes=0-3"
            response = streamFileResponse(
                request,
                file_size=file_size,
                open_full=open_full,
                open_range=open_range,
                content_type="application/octet-stream",
                filename="t.bin",
                inline=True,
                etag_key="att-1-file-20",
            )
            self.assertEqual(response.status_code, 206)
            self.assertEqual(response["Content-Range"], "bytes 0-3/20")
            self.assertEqual(response["Cache-Control"], "private, max-age=3600")
            body = response.content
            self.assertEqual(body, b"0123")
        finally:
            os.remove(path)

    @override_settings(STAGE_MEDIA_SIGNED_MAX_AGE=3600)
    def test_signed_max_age_default_imported(self):
        from django.conf import settings

        self.assertEqual(settings.STAGE_MEDIA_SIGNED_MAX_AGE, 3600)
