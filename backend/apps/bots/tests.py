from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.bots.models import BotBinding, defaultStageFlags
from apps.bots.services import createOrGetBindingForOwner, rotateBotToken
from apps.catalog.models import Customer
from apps.common.permissions import canUploadOrAdvance, canViewStageFiles
from apps.notifications.models import Notification
from apps.orders.models import Order

User = get_user_model()


class BotBindingApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.owner = User.objects.create_user(
            username="buyer1", password="pass123", role="purchase", first_name="采购"
        )
        self.admin = User.objects.create_user(
            username="admin1", password="pass123", role="admin"
        )
        self.customer_user = User.objects.create_user(
            username="cust1", password="pass123", role="customer"
        )

    def test_owner_create_rotate_and_patch(self):
        self.client.force_authenticate(self.owner)
        res = self.client.post("/api/bot/binding/")
        self.assertEqual(res.status_code, 201, res.data)
        token = res.data["data"]["api_token"]
        self.assertTrue(token.startswith("erpbot_"))
        binding_id = res.data["data"]["binding"]["id"]

        res2 = self.client.post("/api/bot/binding/")
        self.assertEqual(res2.status_code, 200)
        self.assertNotIn("api_token", res2.data["data"])

        res3 = self.client.patch(
            "/api/bot/binding/",
            {
                "notify_webhook_url": "https://hooks.example.com/wb",
                "stage_file_view": {**defaultStageFlags(False), "purchase": True},
                "stage_upload": {**defaultStageFlags(False), "purchase": True},
            },
            format="json",
        )
        self.assertEqual(res3.status_code, 200, res3.data)
        self.assertTrue(res3.data["data"]["binding"]["stage_upload"]["purchase"])

        res4 = self.client.post("/api/bot/binding/rotate-token/")
        self.assertEqual(res4.status_code, 200)
        new_token = res4.data["data"]["api_token"]
        self.assertNotEqual(token, new_token)
        self.assertEqual(BotBinding.objects.get(pk=binding_id).id, binding_id)

    def test_customer_cannot_manage_bot(self):
        self.client.force_authenticate(self.customer_user)
        self.assertEqual(self.client.get("/api/bot/binding/").status_code, 403)
        self.assertEqual(self.client.post("/api/bot/binding/").status_code, 403)

    def test_admin_list_bindings(self):
        createOrGetBindingForOwner(owner=self.owner)
        self.client.force_authenticate(self.admin)
        res = self.client.get("/api/bot/bindings/")
        self.assertEqual(res.status_code, 200)
        self.assertGreaterEqual(len(res.data["data"]["items"]), 1)

    def test_webhook_must_be_https(self):
        createOrGetBindingForOwner(owner=self.owner)
        self.client.force_authenticate(self.owner)
        res = self.client.patch(
            "/api/bot/binding/",
            {"notify_webhook_url": "http://evil.example/hook"},
            format="json",
        )
        self.assertEqual(res.status_code, 400)


class BotAuthAndScopeTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.owner = User.objects.create_user(
            username="buyer2", password="pass123", role="purchase"
        )
        self.binding, self.raw = createOrGetBindingForOwner(owner=self.owner)
        self.binding.stage_file_view = {**defaultStageFlags(False), "purchase": True}
        self.binding.stage_upload = {**defaultStageFlags(False), "purchase": True}
        self.binding.notify_webhook_url = "https://hooks.example.com/wb"
        self.binding.save()
        self.customer = Customer.objects.create(name="ACME", name_en="ACME")
        self.order = Order.objects.create(
            order_no="RY-BOT-1",
            name="Bot单",
            customer=self.customer,
            created_by=self.owner,
            delivery_date=timezone.localdate(),
            current_stage=Order.Stage.PURCHASE,
        )

    def test_bot_token_auth_and_daily_summary(self):
        res = self.client.get(
            "/api/bot/daily-summary/",
            HTTP_AUTHORIZATION=f"Bearer {self.raw}",
        )
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["data"]["owner_username"], self.owner.username)
        self.assertIn("summary", res.data["data"])

    def test_invalid_token_401(self):
        res = self.client.get(
            "/api/bot/daily-summary/",
            HTTP_AUTHORIZATION="Bearer erpbot_invalid_token_xxxxxxxxxxxx",
        )
        self.assertEqual(res.status_code, 401)

    def test_jwt_user_cannot_call_daily_summary(self):
        self.client.force_authenticate(self.owner)
        res = self.client.get("/api/bot/daily-summary/")
        self.assertEqual(res.status_code, 403)
        self.assertEqual(res.data["code"], "BOT_TOKEN_REQUIRED")

    def test_bot_login_password_rejected(self):
        bot_user = self.binding.bot_user
        bot_user.set_password("pass123")
        bot_user.save()
        res = self.client.post(
            "/api/auth/login/",
            {"username": bot_user.username, "password": "pass123"},
            format="json",
        )
        self.assertIn(res.status_code, (400, 401))

    def test_stage_file_permissions_follow_bot_flags(self):
        bot = self.binding.bot_user
        bot._bot_binding = self.binding
        self.assertTrue(canViewStageFiles(bot, "purchase"))
        self.assertTrue(canUploadOrAdvance(bot, "purchase"))
        self.assertFalse(canViewStageFiles(bot, "warehouse"))
        self.assertFalse(canUploadOrAdvance(bot, "warehouse"))

    def test_rotate_invalidates_old_token(self):
        old = self.raw
        new = rotateBotToken(self.binding)
        res_old = self.client.get(
            "/api/bot/daily-summary/",
            HTTP_AUTHORIZATION=f"Bearer {old}",
        )
        self.assertEqual(res_old.status_code, 401)
        res_new = self.client.get(
            "/api/bot/daily-summary/",
            HTTP_AUTHORIZATION=f"Bearer {new}",
        )
        self.assertEqual(res_new.status_code, 200)


class BotMentionWebhookTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.author = User.objects.create_user(
            username="author_bot", password="pass123", role="admin", first_name="作者"
        )
        self.owner = User.objects.create_user(
            username="mentioned", password="pass123", role="purchase", first_name="被提"
        )
        self.binding, _ = createOrGetBindingForOwner(owner=self.owner)
        self.binding.notify_webhook_url = "https://hooks.example.com/wb"
        self.binding.mention_notify_enabled = True
        self.binding.save()
        self.customer = Customer.objects.create(name="ACME2", name_en="ACME2")
        self.order = Order.objects.create(
            order_no="RY-BOT-M",
            name="提及",
            customer=self.customer,
            created_by=self.author,
            delivery_date=timezone.localdate(),
            current_stage=Order.Stage.ORDER,
        )
        self.client.force_authenticate(self.author)

    @patch("apps.bots.services.enqueueMentionWebhook")
    def test_mention_enqueues_webhook(self, mock_enqueue):
        with self.captureOnCommitCallbacks(execute=True):
            res = self.client.post(
                f"/api/orders/{self.order.id}/stages/order/comments/",
                {
                    "content": (
                        '<p>你好 <span class="mention" data-mention-user-id="%s">@被提</span></p>'
                        % self.owner.id
                    ),
                    "mentioned_user_ids": [self.owner.id],
                },
                format="json",
            )
        self.assertEqual(res.status_code, 201, res.data)
        self.assertTrue(
            Notification.objects.filter(
                event_type="mention", recipient=self.owner
            ).exists()
        )
        self.assertTrue(mock_enqueue.called)
        binding_id, payload = mock_enqueue.call_args.args
        self.assertEqual(binding_id, self.binding.id)
        self.assertEqual(payload["event"], "mention")
        self.assertEqual(payload["order_no"], "RY-BOT-M")
