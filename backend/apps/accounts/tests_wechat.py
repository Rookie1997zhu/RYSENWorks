from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.models import WechatBinding
from apps.accounts.wechat import create_bind_ticket

User = get_user_model()


@override_settings(
    CACHES={
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "wechat-test",
        }
    }
)
class WechatAuthTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = User.objects.create_user(username="purchase", password="purchase123", role="purchase")

    @patch("apps.accounts.views.exchange_code_for_session")
    def test_wechat_login_not_bound_returns_ticket(self, mock_exchange):
        mock_exchange.return_value = {"openid": "oid-1", "unionid": ""}
        res = self.client.post("/api/auth/wechat/login/", {"code": "fake"}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["code"], "WECHAT_NOT_BOUND")
        self.assertIn("bind_ticket", res.data.get("errors") or {})

    @patch("apps.accounts.views.exchange_code_for_session")
    def test_wechat_login_bound_issues_jwt(self, mock_exchange):
        WechatBinding.objects.create(user=self.user, openid="oid-2")
        mock_exchange.return_value = {"openid": "oid-2", "unionid": ""}
        res = self.client.post("/api/auth/wechat/login/", {"code": "fake"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["code"], "OK")
        self.assertIn("access", res.data["data"])
        self.assertEqual(res.data["data"]["user"]["username"], "purchase")

    def test_wechat_bind_success(self):
        ticket = create_bind_ticket("oid-3", "")
        res = self.client.post(
            "/api/auth/wechat/bind/",
            {"username": "purchase", "password": "purchase123", "bind_ticket": ticket},
            format="json",
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["code"], "OK")
        self.assertTrue(WechatBinding.objects.filter(user=self.user, openid="oid-3").exists())
        self.assertTrue(res.data["data"]["user"]["wechat_bound"])

    def test_wechat_bind_bad_password(self):
        ticket = create_bind_ticket("oid-4", "")
        res = self.client.post(
            "/api/auth/wechat/bind/",
            {"username": "purchase", "password": "wrong", "bind_ticket": ticket},
            format="json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["code"], "AUTH_INVALID_CREDENTIALS")

    def test_wechat_bind_already_bound_account(self):
        WechatBinding.objects.create(user=self.user, openid="oid-existing")
        ticket = create_bind_ticket("oid-5", "")
        res = self.client.post(
            "/api/auth/wechat/bind/",
            {"username": "purchase", "password": "purchase123", "bind_ticket": ticket},
            format="json",
        )
        self.assertEqual(res.status_code, 409)
        self.assertEqual(res.data["code"], "WECHAT_ALREADY_BOUND")

    def test_orders_require_auth(self):
        res = self.client.get("/api/orders/")
        self.assertEqual(res.status_code, 401)
