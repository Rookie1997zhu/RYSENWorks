from decimal import Decimal

from django.conf import settings
from django.db import models


class ProformaInvoice(models.Model):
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
        "orders.Order", on_delete=models.CASCADE, related_name="proforma_invoices"
    )
    customer = models.ForeignKey(
        "catalog.Customer",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="proforma_invoices",
    )
    pi_no = models.CharField(max_length=64, blank=True, default="")
    issue_date = models.DateField(null=True, blank=True)
    customer_name = models.CharField(max_length=200, blank=True, default="")
    customer_contact = models.CharField(max_length=100, blank=True, default="")
    customer_phone = models.CharField(max_length=50, blank=True, default="")
    customer_fax = models.CharField(max_length=50, blank=True, default="")
    customer_address = models.TextField(blank=True, default="")
    logistics_note = models.CharField(max_length=200, blank=True, default="")
    offer_note = models.TextField(blank=True, default="")
    payment_terms = models.TextField(blank=True, default="")
    remark = models.TextField(blank=True, default="")
    exchange_rate = models.DecimalField(
        max_digits=12, decimal_places=4, null=True, blank=True
    )
    order_amount_krw = models.DecimalField(
        max_digits=16, decimal_places=2, null=True, blank=True
    )
    freight_note = models.CharField(max_length=200, blank=True, default="")
    freight_amount = models.DecimalField(
        max_digits=16, decimal_places=2, null=True, blank=True
    )
    side_schedule_note = models.CharField(max_length=200, blank=True, default="")
    side_owner_note = models.CharField(max_length=200, blank=True, default="")
    side_payment_note = models.CharField(max_length=200, blank=True, default="")
    side_shipping_note = models.TextField(blank=True, default="")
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
        related_name="created_proforma_invoices",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return f"PI#{self.id} {self.pi_no}"


class ProformaImage(models.Model):
    proforma = models.ForeignKey(
        ProformaInvoice, on_delete=models.CASCADE, related_name="images"
    )
    file = models.ImageField(upload_to="proforma_images/%Y/%m/")
    width = models.PositiveIntegerField(default=0)
    height = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]


class ProformaInvoiceItem(models.Model):
    proforma = models.ForeignKey(
        ProformaInvoice, on_delete=models.CASCADE, related_name="items"
    )
    line_no = models.PositiveIntegerField(default=1)
    source_line_no = models.CharField(max_length=32, blank=True, default="")
    stock_item = models.ForeignKey(
        "inventory.StockItem",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="proforma_items",
    )
    image = models.ForeignKey(
        ProformaImage,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="items",
    )
    model_name = models.CharField(max_length=200, blank=True, default="")
    specification = models.CharField(max_length=200, blank=True, default="")
    end_customer = models.CharField(max_length=200, blank=True, default="")
    quantity = models.DecimalField(
        max_digits=12, decimal_places=4, default=Decimal("0")
    )
    unit_price = models.DecimalField(
        max_digits=12, decimal_places=5, default=Decimal("0")
    )
    real_price = models.DecimalField(
        max_digits=12, decimal_places=6, default=Decimal("0")
    )
    remark = models.TextField(blank=True, default="")
    picture_text = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        ordering = ["line_no", "id"]

    def __str__(self):
        return f"{self.line_no}:{self.model_name}"


class ProformaItemImage(models.Model):
    """Extra pictures for one PI line; primary stays on ProformaInvoiceItem.image."""

    item = models.ForeignKey(
        ProformaInvoiceItem, on_delete=models.CASCADE, related_name="extra_images"
    )
    image = models.ForeignKey(
        ProformaImage, on_delete=models.CASCADE, related_name="item_links"
    )
    sort_order = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ["sort_order", "id"]
        unique_together = (("item", "image"),)
