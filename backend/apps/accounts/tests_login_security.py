import time

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken

from apps.accounts.models import LoginLog

User = get_user_model()


class LoginLogTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username="alice", password="pass123", role="purchase")

    def _login(self, password, **headers):
        return self.client.post(
            "/api/auth/login/", {"username": "alice", "password": password}, format="json", **headers
        )

    def test_success_logged_with_ip_and_client(self):
        res = self._login("pass123", HTTP_X_FORWARDED_FOR="203.0.113.7, 10.0.0.1", HTTP_X_CLIENT="web")
        self.assertEqual(res.status_code, 200)
        self.assertIn("access", res.data["data"])
        log = LoginLog.objects.get()
        self.assertTrue(log.success)
        self.assertEqual(log.user, self.user)
        self.assertEqual(log.ip, "203.0.113.7")
        self.assertEqual(log.client, "web")

    def test_android_client_header_accepted(self):
        res = self._login("pass123", HTTP_X_CLIENT="android")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(LoginLog.objects.get().client, "android")

    def test_failures_logged(self):
        for _ in range(3):
            self.assertEqual(self._login("wrong").status_code, 401)
        logs = LoginLog.objects.filter(success=False)
        self.assertEqual(logs.count(), 3)
        self.assertEqual(logs.first().reason, "AUTH_INVALID_CREDENTIALS")
        self.assertEqual(logs.first().user, self.user)

    def test_disabled_user_reason(self):
        self.user.is_active = False
        self.user.save()
        self._login("pass123")
        self.assertEqual(LoginLog.objects.get().reason, "AUTH_USER_DISABLED")

    def test_console_list_admin_only(self):
        self._login("wrong")
        admin = User.objects.create_user(username="admin", password="x", role="admin")
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.get("/api/console/login-logs/").status_code, 403)
        self.client.force_authenticate(admin)
        res = self.client.get("/api/console/login-logs/", {"success": "false"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["data"]["pagination"]["count"], 1)


class TokenRevocationTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="pass123", role="admin")
        self.user = User.objects.create_user(username="bob", password="pass123", role="warehouse")
        login = APIClient().post("/api/auth/login/", {"username": "bob", "password": "pass123"}, format="json")
        self.access = login.data["data"]["access"]
        self.refresh = login.data["data"]["refresh"]
        self.admin_client = APIClient()
        self.admin_client.force_authenticate(self.admin)

    def _me(self):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {self.access}")
        return client.get("/api/auth/me/")

    def _refresh(self):
        return APIClient().post("/api/auth/refresh/", {"refresh": self.refresh}, format="json")

    def test_force_logout_revokes_access_and_refresh(self):
        self.assertEqual(self._me().status_code, 200)
        res = self.admin_client.post(f"/api/users/{self.user.id}/force-logout/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self._me().status_code, 401)
        self.assertEqual(self._refresh().status_code, 401)
        self.assertTrue(BlacklistedToken.objects.filter(token__user=self.user).exists())

    def test_deactivate_revokes_refresh(self):
        self.admin_client.patch(f"/api/users/{self.user.id}/", {"is_active": False}, format="json")
        self.assertEqual(self._refresh().status_code, 401)

    def test_relogin_after_force_logout_works(self):
        self.admin_client.post(f"/api/users/{self.user.id}/force-logout/")
        # iat has second precision; a token issued in the same second as the revoke is ambiguous
        time.sleep(1.1)
        login = APIClient().post("/api/auth/login/", {"username": "bob", "password": "pass123"}, format="json")
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['data']['access']}")
        self.assertEqual(client.get("/api/auth/me/").status_code, 200)

    def test_cannot_force_logout_self(self):
        res = self.admin_client.post(f"/api/users/{self.admin.id}/force-logout/")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["code"], "USER_FORCE_LOGOUT_SELF")

    def test_refresh_still_works_normally(self):
        res = self._refresh()
        self.assertEqual(res.status_code, 200)
        self.assertIn("access", res.data["data"])
