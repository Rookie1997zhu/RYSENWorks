from django.conf import settings
from django.db import models
from django.utils import timezone


class BehaviorEvent(models.Model):
    """Raw behavior event. Dashboards read BehaviorDailyStat, not this table."""

    class EventType(models.TextChoices):
        PAGEVIEW = "pageview", "页面浏览"
        PAGE_STAY = "page_stay", "页面停留"
        ACTION = "action", "功能操作"
        SEARCH = "search", "搜索"
        API = "api", "接口异常/慢请求（前端）"
        ERROR = "error", "前端错误"
        RAGE_CLICK = "rage_click", "连续点击"
        SERVER_SLOW = "server_slow", "服务端慢请求"
        SERVER_ERROR = "server_error", "服务端错误"

    class Client(models.TextChoices):
        WEB = "web", "Web"
        MINIAPP = "miniapp", "小程序"
        ANDROID = "android", "安卓 App"
        SERVER = "server", "服务端"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="behavior_events",
    )
    role = models.CharField(max_length=20, blank=True, default="")
    session_key = models.CharField(max_length=64, blank=True, default="")
    event_type = models.CharField(max_length=20, choices=EventType.choices)
    route = models.CharField(max_length=255, blank=True, default="")
    target = models.CharField(max_length=255, blank=True, default="")
    duration_ms = models.PositiveIntegerField(null=True, blank=True)
    status_code = models.PositiveSmallIntegerField(null=True, blank=True)
    meta = models.JSONField(default=dict, blank=True)
    client = models.CharField(max_length=10, choices=Client.choices, default=Client.WEB)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["created_at"], name="analytics_event_created"),
            models.Index(fields=["event_type", "created_at"], name="analytics_event_type_time"),
            models.Index(fields=["user", "created_at"], name="analytics_event_user_time"),
        ]

    def __str__(self):
        return f"{self.event_type} {self.route} {self.created_at:%Y-%m-%d %H:%M}"


class BehaviorDailyStat(models.Model):
    """Per-day aggregate; one row per (date, dimension, key)."""

    class Dimension(models.TextChoices):
        OVERVIEW = "overview", "概览"
        PAGE = "page", "页面"
        ACTION = "action", "功能"
        SEARCH = "search", "搜索词"
        API = "api", "接口"
        ERROR = "error", "错误"
        RAGE_CLICK = "rage_click", "连续点击"
        USER = "user", "用户"
        CLIENT = "client", "终端"

    date = models.DateField()
    dimension = models.CharField(max_length=20, choices=Dimension.choices)
    key = models.CharField(max_length=255, blank=True, default="")
    count = models.PositiveIntegerField(default=0)
    user_count = models.PositiveIntegerField(default=0)
    error_count = models.PositiveIntegerField(default=0)
    duration_sum = models.BigIntegerField(default=0)
    duration_count = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "dimension", "-count"]
        constraints = [
            models.UniqueConstraint(
                fields=["date", "dimension", "key"], name="analytics_stat_unique_key"
            ),
        ]
        indexes = [
            models.Index(fields=["dimension", "date"], name="analytics_stat_dim_date"),
        ]

    def __str__(self):
        return f"{self.date} {self.dimension}:{self.key}={self.count}"


class BehaviorWeeklyReport(models.Model):
    """AI-generated weekly summary built from BehaviorDailyStat only."""

    class Status(models.TextChoices):
        PENDING = "pending", "生成中"
        DONE = "done", "已生成"
        FAILED = "failed", "失败"

    week_start = models.DateField(unique=True)
    week_end = models.DateField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    summary = models.TextField(blank=True, default="")
    stats_snapshot = models.JSONField(default=dict, blank=True)
    error = models.CharField(max_length=500, blank=True, default="")
    provider = models.CharField(max_length=30, blank=True, default="")
    model_name = models.CharField(max_length=100, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="behavior_weekly_reports",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-week_start"]

    def __str__(self):
        return f"{self.week_start}~{self.week_end} {self.status}"
