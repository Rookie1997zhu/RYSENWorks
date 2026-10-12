import io

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image
from rest_framework.test import APIClient

User = get_user_model()

MEMORY_STORAGE = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}


def tiny_png(name="avatar.png"):
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "red").save(buf, format="PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


@override_settings(STORAGES=MEMORY_STORAGE)
class MeAvatarTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="avatar_user", password="pass123", role="purchase", first_name="李四"
        )
        self.other = User.objects.create_user(
            username="avatar_other", password="pass123", role="warehouse", first_name="王五"
        )

    def test_upload_rejects_non_image_and_oversize(self):
        self.client.force_authenticate(self.user)
        text = SimpleUploadedFile("note.txt", b"hello", content_type="text/plain")
        bad_type = self.client.post("/api/auth/me/avatar/", {"file": text}, format="multipart")
        self.assertEqual(bad_type.status_code, 400)
        self.assertEqual(bad_type.data["code"], "VALIDATION_ERROR")
        self.user.refresh_from_db()
        self.assertFalse(self.user.avatar)

        huge = SimpleUploadedFile("big.png", b"x" * (2 * 1024 * 1024 + 1), content_type="image/png")
        too_big = self.client.post("/api/auth/me/avatar/", {"file": huge}, format="multipart")
        self.assertEqual(too_big.status_code, 400)
        self.assertEqual(too_big.data["code"], "VALIDATION_ERROR")
        self.user.refresh_from_db()
        self.assertFalse(self.user.avatar)

    def test_upload_and_delete_only_self(self):
        self.client.force_authenticate(user=None)
        denied = self.client.post("/api/auth/me/avatar/", {"file": tiny_png()}, format="multipart")
        self.assertEqual(denied.status_code, 401)

        self.client.force_authenticate(self.user)
        uploaded = self.client.post("/api/auth/me/avatar/", {"file": tiny_png()}, format="multipart")
        self.assertEqual(uploaded.status_code, 200, uploaded.data)
        self.assertTrue(uploaded.data["data"]["avatar_url"])
        self.user.refresh_from_db()
        self.other.refresh_from_db()
        self.assertTrue(self.user.avatar)
        self.assertFalse(self.other.avatar)

        removed = self.client.delete("/api/auth/me/avatar/")
        self.assertEqual(removed.status_code, 200, removed.data)
        self.assertEqual(removed.data["data"]["avatar_url"], "")
        self.user.refresh_from_db()
        self.assertFalse(self.user.avatar)
