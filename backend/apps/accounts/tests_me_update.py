from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

User = get_user_model()


class MeUpdateTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="worker", password="pass123", role="production", first_name="旧名"
        )
        self.client.force_authenticate(user=self.user)

    def test_patch_updates_name_and_email(self):
        res = self.client.patch(
            "/api/auth/me/", {"first_name": "新名", "email": "new@example.com"}, format="json"
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["data"]["first_name"], "新名")
        self.user.refresh_from_db()
        self.assertEqual((self.user.first_name, self.user.email), ("新名", "new@example.com"))

    def test_patch_ignores_role_and_active_flags(self):
        res = self.client.patch(
            "/api/auth/me/",
            {"first_name": "新名", "role": "admin", "is_active": False, "username": "hacker"},
            format="json",
        )
        self.assertEqual(res.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(
            (self.user.role, self.user.is_active, self.user.username),
            ("production", True, "worker"),
        )

    def test_patch_rejects_invalid_email(self):
        res = self.client.patch("/api/auth/me/", {"email": "not-an-email"}, format="json")
        self.assertEqual(res.status_code, 400)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "")
