from decimal import Decimal

from django.conf import settings
from django.db import models


class Bom(models.Model):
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
        "orders.Order", on_delete=models.CASCADE, related_name="boms"
    )
    title = models.CharField(max_length=200, blank=True, default="")
    version = models.CharField(max_length=32, blank=True, default="V 1.0P")
    doc_date = models.DateField(null=True, blank=True)
    author = models.CharField(max_length=64, blank=True, default="")
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.DRAFT
    )
    plan_quantity = models.PositiveIntegerField(null=True, blank=True)
    sale_price = models.DecimalField(
        max_digits=12, decimal_places=4, null=True, blank=True
    )
    exchange_rate = models.DecimalField(
        max_digits=10, decimal_places=4, null=True, blank=True
    )
    generation_status = models.CharField(
        max_length=20,
        choices=GenerationStatus.choices,
        default=GenerationStatus.IDLE,
    )
    generation_error = models.CharField(max_length=500, blank=True, default="")
    remark = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_boms",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return f"BOM#{self.id} {self.title}"


class BomImage(models.Model):
    bom = models.ForeignKey(Bom, on_delete=models.CASCADE, related_name="images")
    file = models.ImageField(upload_to="bom_images/%Y/%m/")
    width = models.PositiveIntegerField(default=0)
    height = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]


class BomItem(models.Model):
    class RowType(models.TextChoices):
        GROUP = "group", "分组"
        PRODUCT = "product", "产品"
        ITEM = "item", "明细"

    bom = models.ForeignKey(Bom, on_delete=models.CASCADE, related_name="items")
    line_no = models.PositiveIntegerField(default=1)
    row_type = models.CharField(
        max_length=10, choices=RowType.choices, default=RowType.ITEM
    )
    seq_no = models.CharField(max_length=16, blank=True, default="")
    group_label = models.CharField(max_length=64, blank=True, default="")
    level = models.PositiveSmallIntegerField(default=0)
    stock_item = models.ForeignKey(
        "inventory.StockItem",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="bom_items",
    )
    image = models.ForeignKey(
        BomImage,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="items",
    )
    part_name = models.CharField(max_length=200, blank=True, default="")
    description = models.TextField(blank=True, default="")
    material_note = models.TextField(blank=True, default="")
    ref_no = models.CharField(max_length=100, blank=True, default="")
    type1 = models.CharField(max_length=100, blank=True, default="")
    type_note = models.CharField(max_length=100, blank=True, default="")
    official_vendor = models.CharField(max_length=200, blank=True, default="")
    quantity = models.DecimalField(
        max_digits=14, decimal_places=6, default=Decimal("0")
    )
    quantity_formula = models.CharField(max_length=200, blank=True, default="")
    unit_price = models.DecimalField(
        max_digits=14, decimal_places=6, default=Decimal("0")
    )
    unit_price_formula = models.CharField(max_length=200, blank=True, default="")
    amount = models.DecimalField(
        max_digits=16, decimal_places=6, default=Decimal("0")
    )
    content_note = models.CharField(max_length=200, blank=True, default="")
    vendor_name = models.CharField(max_length=200, blank=True, default="")
    vendor_contact = models.CharField(max_length=100, blank=True, default="")
    vendor_phone = models.CharField(max_length=50, blank=True, default="")
    remark = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["line_no", "id"]

    def __str__(self):
        return f"{self.line_no}:{self.part_name}"
