from decimal import Decimal

from django.conf import settings
from django.db import models


class Ordersheet(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "草稿"
        CONFIRMED = "confirmed", "已确认"

    class GenerationStatus(models.TextChoices):
        IDLE = "idle", "未生成"
        PENDING = "pending", "排队中"
        PROCESSING = "processing", "生成中"
        DONE = "done", "已完成"
        FAILED = "failed", "失败"

    order = models.ForeignKey(
        "orders.Order", on_delete=models.CASCADE, related_name="ordersheets"
    )
    customer_display = models.CharField(max_length=300, blank=True, default="")
    end_customer_display = models.CharField(max_length=300, blank=True, default="")
    order_date = models.DateField(null=True, blank=True)
    export_date = models.DateField(null=True, blank=True)
    export_method = models.CharField(max_length=200, blank=True, default="")
    note = models.CharField(max_length=500, blank=True, default="")
    design_issue = models.TextField(blank=True, default="")
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.DRAFT
    )
    generation_status = models.CharField(
        max_length=20,
        choices=GenerationStatus.choices,
        default=GenerationStatus.IDLE,
    )
    generation_error = models.CharField(max_length=500, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_ordersheets",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return f"Ordersheet#{self.id} order={self.order_id}"


class OrdersheetImage(models.Model):
    ordersheet = models.ForeignKey(
        Ordersheet, on_delete=models.CASCADE, related_name="images"
    )
    file = models.ImageField(upload_to="ordersheet_images/%Y/%m/")
    width = models.PositiveIntegerField(default=0)
    height = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]


class OrdersheetItem(models.Model):
    ordersheet = models.ForeignKey(
        Ordersheet, on_delete=models.CASCADE, related_name="items"
    )
    line_no = models.PositiveIntegerField(default=1)
    description = models.CharField(max_length=300, blank=True, default="")
    model_no = models.CharField(max_length=200, blank=True, default="")
    quantity = models.DecimalField(
        max_digits=12, decimal_places=4, default=Decimal("0")
    )
    spare_quantity = models.DecimalField(
        max_digits=12, decimal_places=4, default=Decimal("0")
    )
    note_link = models.CharField(max_length=500, blank=True, default="")
    hs_code = models.CharField(max_length=50, blank=True, default="")
    picture_text = models.CharField(max_length=500, blank=True, default="")
    image = models.ForeignKey(
        OrdersheetImage,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="items",
    )

    class Meta:
        ordering = ["line_no", "id"]

    def __str__(self):
        return f"{self.line_no}:{self.description}"


class OrdersheetItemImage(models.Model):
    """Extra pictures for one Ordersheet line; primary stays on OrdersheetItem.image."""

    item = models.ForeignKey(
        OrdersheetItem, on_delete=models.CASCADE, related_name="extra_images"
    )
    image = models.ForeignKey(
        OrdersheetImage, on_delete=models.CASCADE, related_name="item_links"
    )
    sort_order = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ["sort_order", "id"]
        unique_together = (("item", "image"),)
