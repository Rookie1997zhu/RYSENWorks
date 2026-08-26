from django.conf import settings
from django.db import models


class StockItem(models.Model):
    product = models.OneToOneField("catalog.Product", on_delete=models.CASCADE, related_name="stock")
    quantity = models.PositiveIntegerField(default=0)
    specification = models.CharField(max_length=200, blank=True, default="")
    model_no = models.CharField(max_length=200, blank=True, default="")
    shelf_location = models.CharField(max_length=200, blank=True, default="")
    supplier_name = models.CharField(max_length=200, blank=True, default="")
    image = models.ImageField(upload_to="stock_images/%Y/%m/", blank=True, null=True)
    is_deleted = models.BooleanField(default=False)
    delete_reason = models.CharField(max_length=500, blank=True, default="")
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="deleted_stock_items",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["product__code"]

    def __str__(self):
        return f"{self.product} = {self.quantity}"


class StockMovement(models.Model):
    class MovementType(models.TextChoices):
        IN = "in", "入库"
        OUT = "out", "出库"

    product = models.ForeignKey("catalog.Product", on_delete=models.PROTECT, related_name="movements")
    movement_type = models.CharField(max_length=10, choices=MovementType.choices)
    quantity = models.PositiveIntegerField()
    reason = models.CharField(max_length=500)
    balance_after = models.PositiveIntegerField()
    operated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="stock_movements"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["product", "-created_at"], name="stockmv_product_created"),
        ]
