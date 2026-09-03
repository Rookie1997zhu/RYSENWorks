from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.notifications.models import Notification
from apps.orders.models import Order

User = get_user_model()


class CommentMentionTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.author = User.objects.create_user(
            username="author1", password="pass123", role="admin", first_name="作者"
        )
        self.target = User.objects.create_user(
            username="target1", password="pass123", role="purchase", first_name="被提及"
        )
        self.other = User.objects.create_user(
            username="other1", password="pass123", role="warehouse", first_name="其他人"
        )
        self.customer = Customer.objects.create(name="ACME", name_en="ACME")
        self.order = Order.objects.create(
            order_no="RY-MENTION",
            name="提及测试",
            customer=self.customer,
            created_by=self.author,
            delivery_date=timezone.localdate(),
            current_stage=Order.Stage.ORDER,
        )
        self.client.force_authenticate(user=self.author)

    def test_mentionable_users(self):
        res = self.client.get("/api/users/mentionable/", {"search": "target"})
        self.assertEqual(res.status_code, 200)
        ids = {item["id"] for item in res.data["data"]}
        self.assertIn(self.target.id, ids)
        self.assertNotIn(self.author.id, ids)  # still listed if search matches; author is admin
        # customer role excluded
        customer_user = User.objects.create_user(
            username="cust1", password="pass123", role="customer", customer=self.customer
        )
        res2 = self.client.get("/api/users/mentionable/", {"search": "cust"})
        ids2 = {item["id"] for item in res2.data["data"]}
        self.assertNotIn(customer_user.id, ids2)

    def test_comment_creates_directed_mention_notification(self):
        res = self.client.post(
            f"/api/orders/{self.order.id}/stages/order/comments/",
            {
                "content": '<p>你好 <span class="mention" data-mention-user-id="%s">@被提及</span></p>'
                % self.target.id,
                "mentioned_user_ids": [self.target.id],
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        mentions = Notification.objects.filter(event_type="mention", recipient=self.target)
        self.assertEqual(mentions.count(), 1)
        # other user should not see directed mention
        self.client.force_authenticate(user=self.other)
        inbox = self.client.get("/api/notifications/")
        self.assertEqual(inbox.status_code, 200)
        event_types = [n["event_type"] for n in inbox.data["data"]["items"]]
        self.assertNotIn("mention", event_types)
        # target sees mention
        self.client.force_authenticate(user=self.target)
        inbox2 = self.client.get("/api/notifications/")
        types2 = [n["event_type"] for n in inbox2.data["data"]["items"]]
        self.assertIn("mention", types2)

    def test_invalid_mentioned_user_rejected(self):
        res = self.client.post(
            f"/api/orders/{self.order.id}/stages/order/comments/",
            {"content": "<p>hi</p>", "mentioned_user_ids": [999999]},
            format="json",
        )
        self.assertEqual(res.status_code, 400)
