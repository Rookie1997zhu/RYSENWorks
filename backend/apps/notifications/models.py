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
        DELIVERY_DUE = "delivery_due", "交期临近"
        MILESTONE_DUE = "milestone_due", "节点临近"

    order = models.ForeignKey("orders.Order", on_delete=models.CASCADE, related_name="notifications")
    stage = models.CharField(max_length=20)
    event_type = models.CharField(max_length=20, choices=EventType.choices)
    summary = models.CharField(max_length=255)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="acted_notifications",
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


class AppPushDevice(models.Model):
    class Platform(models.TextChoices):
        ANDROID = "android", "Android"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="app_push_devices",
    )
    client_id = models.CharField(max_length=128, unique=True)
    platform = models.CharField(max_length=20, choices=Platform.choices, default=Platform.ANDROID)
    app_version = models.CharField(max_length=32, blank=True, default="")
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["user", "is_active"], name="apppush_user_active"),
        ]

    def __str__(self):
        return f"{self.user_id}:{self.platform}:{self.client_id}"


class OrderDateReminderLog(models.Model):
    class Kind(models.TextChoices):
        DELIVERY = "delivery", "交期"
        MILESTONE = "milestone", "节点"

    order = models.ForeignKey(
        "orders.Order",
        on_delete=models.CASCADE,
        related_name="date_reminder_logs",
    )
    milestone = models.ForeignKey(
        "orders.OrderMilestone",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="date_reminder_logs",
    )
    kind = models.CharField(max_length=20, choices=Kind.choices)
    target_date = models.DateField()
    offset_days = models.IntegerField(
        help_text="正数=提前天数，0=当天，负数=逾期天数",
    )
    notification = models.ForeignKey(
        Notification,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="date_reminder_logs",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["order", "target_date"], name="ord_date_rem_order_tgt"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["order", "milestone", "kind", "target_date", "offset_days"],
                name="uniq_order_date_reminder",
                nulls_distinct=False,
            ),
        ]

    def __str__(self):
        return f"{self.kind}:{self.order_id}:{self.target_date}:{self.offset_days}"
