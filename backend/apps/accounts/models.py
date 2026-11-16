from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "admin", "管理员"
        PURCHASE = "purchase", "采购"
        WAREHOUSE = "warehouse", "仓库"
        PRODUCTION = "production", "生产"
        CUSTOMER = "customer", "客户"
        BOT = "bot", "Bot"

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.PURCHASE)
    # 入职日期：年假额度按自然年度从此推算；老账号为空时额度为 0。
    hire_date = models.DateField(null=True, blank=True)
    avatar = models.ImageField(upload_to="avatars/", null=True, blank=True)
    customer = models.ForeignKey(
        "catalog.Customer",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="portal_users",
    )
    # Tokens issued (iat) before this moment are rejected: force logout / deactivation.
    auth_revoked_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.username}({self.role})"


class LoginLog(models.Model):
    class Method(models.TextChoices):
        PASSWORD = "password", "账号密码"
        WECHAT = "wechat", "微信登录"
        WECHAT_BIND = "wechat_bind", "微信绑定"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="login_logs",
    )
    username = models.CharField(max_length=150, blank=True, default="")
    method = models.CharField(max_length=20, choices=Method.choices, default=Method.PASSWORD)
    success = models.BooleanField(default=False)
    reason = models.CharField(max_length=64, blank=True, default="")
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True, default="")
    client = models.CharField(max_length=20, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["user", "-created_at"], name="accounts_login_user_time"),
            models.Index(fields=["success", "-created_at"], name="accounts_login_ok_time"),
        ]

    def __str__(self):
        return f"{self.username} {self.method} {'ok' if self.success else self.reason}"


class RoleStageFilePermission(models.Model):
    class Stage(models.TextChoices):
        ORDER = "order", "订单"
        PURCHASE = "purchase", "采购"
        WAREHOUSE = "warehouse", "仓库"
        PRODUCTION = "production", "生产"
        SHIPPING = "shipping", "出货"

    role = models.CharField(max_length=20, choices=User.Role.choices)
    stage = models.CharField(max_length=20, choices=Stage.choices)
    can_view = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["role", "stage"], name="uniq_role_stage_file_perm"),
        ]
        ordering = ["role", "stage"]

    def __str__(self):
        return f"{self.role}:{self.stage}={self.can_view}"


class RolePermission(models.Model):
    """Override of a registry default for one configurable role × permission code."""

    role = models.CharField(max_length=20, choices=User.Role.choices)
    code = models.CharField(max_length=64)
    allowed = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["role", "code"], name="uniq_role_permission_code"),
        ]
        ordering = ["role", "code"]
        indexes = [
            models.Index(fields=["role"], name="accounts_roleperm_role"),
        ]

    def __str__(self):
        return f"{self.role}:{self.code}={self.allowed}"


class StaffWorkStatus(models.Model):
    """内部员工工作状态（居家/出差等）；与休假审批独立，展示时休假优先。"""

    class Status(models.TextChoices):
        ON_SITE = "on_site", "在岗"
        REMOTE = "remote", "居家办公"
        TRAVEL = "travel", "出差"
        OTHER = "other", "其他"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="work_status",
    )
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.ON_SITE,
    )
    note = models.CharField(max_length=200, blank=True, default="")
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="updated_work_statuses",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "员工工作状态"
        verbose_name_plural = "员工工作状态"

    def __str__(self):
        return f"{self.user_id}:{self.status}"


class WechatBinding(models.Model):
    """微信小程序 openid 与员工账号的一对一绑定。"""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="wechat_binding",
    )
    openid = models.CharField(max_length=64, unique=True, db_index=True)
    unionid = models.CharField(max_length=64, blank=True, default="", null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "微信绑定"
        verbose_name_plural = "微信绑定"

    def __str__(self):
        return f"{self.openid} -> {self.user_id}"
