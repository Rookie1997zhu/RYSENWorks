import io

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.notifications.models import Notification
from apps.orders.models import Order, StageComment

User = get_user_model()


class CommentReplyAndUnreadHintTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.author = User.objects.create_user(
            username="reply_author", password="pass123", role="admin", first_name="作者"
        )
        self.parent_author = User.objects.create_user(
            username="parent_user", password="pass123", role="purchase", first_name="楼主"
        )
        self.mentioned = User.objects.create_user(
            username="mention_user", password="pass123", role="warehouse", first_name="被提"
        )
        self.customer = Customer.objects.create(name="ACME", name_en="ACME")
        self.order = Order.objects.create(
            order_no="RY-REPLY",
            name="回复测试",
            customer=self.customer,
            created_by=self.parent_author,
            delivery_date=timezone.localdate(),
            current_stage=Order.Stage.ORDER,
        )
        self.root = StageComment.objects.create(
            order=self.order,
            stage=Order.Stage.ORDER,
            content="<p>主留言</p>",
            author=self.parent_author,
        )

    def test_one_level_reply_notifies_parent_without_broadcast(self):
        self.client.force_authenticate(user=self.author)
        res = self.client.post(
            f"/api/orders/{self.order.id}/comments/",
            {
                "stage": "order",
                "content": "<p>这是回复</p>",
                "parent_id": self.root.id,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["data"]["parent_id"], self.root.id)
        self.assertEqual(res.data["data"]["parent_author_name"], "楼主")

        self.assertEqual(
            Notification.objects.filter(event_type="comment", comment_id=res.data["data"]["id"]).count(),
            0,
        )
        replies = Notification.objects.filter(
            event_type="reply", recipient=self.parent_author, comment_id=res.data["data"]["id"]
        )
        self.assertEqual(replies.count(), 1)

        self.client.force_authenticate(user=self.parent_author)
        listing = self.client.get("/api/orders/")
        self.assertEqual(listing.status_code, 200)
        row = next(o for o in listing.data["data"]["items"] if o["id"] == self.order.id)
        self.assertTrue(row["has_unread_reply"])
        self.assertFalse(row["has_unread_mention"])

    def test_nested_reply_rejected(self):
        self.client.force_authenticate(user=self.author)
        child = StageComment.objects.create(
            order=self.order,
            stage=Order.Stage.ORDER,
            content="<p>一层</p>",
            author=self.author,
            parent=self.root,
        )
        res = self.client.post(
            f"/api/orders/{self.order.id}/stages/order/comments/",
            {"content": "<p>二层</p>", "parent_id": child.id},
            format="json",
        )
        self.assertEqual(res.status_code, 400)

    def test_self_reply_skips_notification(self):
        self.client.force_authenticate(user=self.parent_author)
        res = self.client.post(
            f"/api/orders/{self.order.id}/comments/",
            {
                "stage": "order",
                "content": "<p>自己回自己</p>",
                "parent_id": self.root.id,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(
            Notification.objects.filter(event_type="reply", comment_id=res.data["data"]["id"]).count(),
            0,
        )

    def test_reply_excludes_parent_from_duplicate_mention(self):
        self.client.force_authenticate(user=self.author)
        res = self.client.post(
            f"/api/orders/{self.order.id}/comments/",
            {
                "stage": "order",
                "content": '<p>回复并@ <span class="mention" data-mention-user-id="%s">@楼主</span> '
                '<span class="mention" data-mention-user-id="%s">@被提</span></p>'
                % (self.parent_author.id, self.mentioned.id),
                "parent_id": self.root.id,
                "mentioned_user_ids": [self.parent_author.id, self.mentioned.id],
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        comment_id = res.data["data"]["id"]
        self.assertEqual(
            Notification.objects.filter(event_type="reply", recipient=self.parent_author, comment_id=comment_id).count(),
            1,
        )
        self.assertEqual(
            Notification.objects.filter(
                event_type="mention", recipient=self.parent_author, comment_id=comment_id
            ).count(),
            0,
        )
        self.assertEqual(
            Notification.objects.filter(
                event_type="mention", recipient=self.mentioned, comment_id=comment_id
            ).count(),
            1,
        )

    def test_mention_sets_list_hint(self):
        self.client.force_authenticate(user=self.author)
        res = self.client.post(
            f"/api/orders/{self.order.id}/comments/",
            {
                "stage": "order",
                "content": '<p>hi <span class="mention" data-mention-user-id="%s">@被提</span></p>'
                % self.mentioned.id,
                "mentioned_user_ids": [self.mentioned.id],
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        self.client.force_authenticate(user=self.mentioned)
        listing = self.client.get("/api/orders/")
        row = next(o for o in listing.data["data"]["items"] if o["id"] == self.order.id)
        self.assertTrue(row["has_unread_mention"])
        self.assertFalse(row["has_unread_reply"])
        self.assertTrue(row["has_unread"])

    @override_settings(
        STORAGES={
            "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
        }
    )
    def test_comment_author_avatar_url(self):
        self.client.force_authenticate(user=self.parent_author)
        empty = self.client.get(f"/api/orders/{self.order.id}/comments/")
        self.assertEqual(empty.status_code, 200, empty.data)
        row = next(item for item in empty.data["data"] if item["id"] == self.root.id)
        self.assertEqual(row["author_name"], "楼主")
        self.assertEqual(row["author_avatar_url"], "")

        buf = io.BytesIO()
        Image.new("RGB", (8, 8), "blue").save(buf, format="PNG")
        upload = SimpleUploadedFile("face.png", buf.getvalue(), content_type="image/png")
        self.parent_author.avatar.save("face.png", upload, save=True)

        listed = self.client.get(f"/api/orders/{self.order.id}/comments/")
        row = next(item for item in listed.data["data"] if item["id"] == self.root.id)
        self.assertTrue(row["author_avatar_url"])
