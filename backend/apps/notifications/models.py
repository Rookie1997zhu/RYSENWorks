from django.conf import settings
from django.db import models


class Notification(models.Model):
    class EventType(models.TextChoices):
        COMMENT = "comment", "留言"
        UPLOAD = "upload", "上传附件"
        ADVANCE = "advance", "推进阶段"
        ROLLBACK = "rollback", "回档"
        MENTION = "mention", "提及"
        REPLY = "reply", "回复"

    order = models.ForeignKey("orders.Order", on_delete=models.CASCADE, related_name="notifications")
    stage = models.CharField(max_length=20)
    event_type = models.CharField(max_length=20, choices=EventType.choices)
    summary = models.CharField(max_length=255)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="acted_notifications"
    )
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="received_notifications",
        help_text="定向通知收件人；为空表示广播（全员可见）",
    )
    attachment = models.ForeignKey(
        "orders.StageAttachment", null=True, blank=True, on_delete=models.SET_NULL
    )
    comment = models.ForeignKey(
        "orders.StageComment", null=True, blank=True, on_delete=models.SET_NULL
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["-created_at"], name="notif_created_desc"),
            models.Index(fields=["order", "actor"], name="notif_order_actor"),
            models.Index(fields=["recipient", "-created_at"], name="notif_recipient_created"),
        ]


class NotificationRead(models.Model):
    notification = models.ForeignKey(Notification, on_delete=models.CASCADE, related_name="reads")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_reads"
    )
    read_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("notification", "user")
        indexes = [
            models.Index(fields=["user", "notification"], name="notifread_user_notif"),
        ]


class WechatSubscribeGrant(models.Model):
    class TemplateKey(models.TextChoices):
        COMMENT = "comment", "留言"
        UPLOAD = "upload", "上传附件"
        ADVANCE = "advance", "推进阶段"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="wechat_subscribe_grants",
    )
    template_key = models.CharField(max_length=20, choices=TemplateKey.choices)
    remaining = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("user", "template_key")
        indexes = [
            models.Index(fields=["user", "template_key"], name="wxsub_user_key"),
        ]

    def __str__(self):
        return f"{self.user_id}:{self.template_key}={self.remaining}"
