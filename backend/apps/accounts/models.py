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

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.PURCHASE)
    customer = models.ForeignKey(
        "catalog.Customer",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="portal_users",
    )

    def __str__(self):
        return f"{self.username}({self.role})"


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
