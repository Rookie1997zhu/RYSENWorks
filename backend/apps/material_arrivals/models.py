from django.conf import settings
from django.db import models


class ArrivalImport(models.Model):
    """一次确认后的来料覆盖导入。保留历史，便于对照和用原文件恢复。"""

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="arrival_imports",
    )
    file_name = models.CharField(max_length=255)
    source_file = models.FileField(upload_to="arrival_imports/%Y/%m/", blank=True)
    sheet_name = models.CharField(max_length=100)
    row_count = models.PositiveIntegerField(default=0)
    added_count = models.PositiveIntegerField(default=0)
    updated_count = models.PositiveIntegerField(default=0)
    removed_count = models.PositiveIntegerField(default=0)
    changed_count = models.PositiveIntegerField(default=0)
    removed_rows = models.JSONField(default=list, blank=True)
    removed_truncated = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return f"{self.sheet_name} #{self.pk}"


class ArrivalRow(models.Model):
    class Status(models.TextChoices):
        COMPLETE = "complete", "已到齐"
        PARTIAL = "partial", "部分到货"
        PENDING = "pending", "未到货"

    customer_order_no = models.CharField(max_length=64, blank=True, default="")
    po_no = models.CharField(max_length=64, blank=True, default="")
    order_date = models.DateField(null=True, blank=True)
    part_name = models.CharField(max_length=200, blank=True, default="")
    specification = models.TextField(blank=True, default="")
    unit_price = models.DecimalField(max_digits=14, decimal_places=6, null=True, blank=True)
    total_price = models.DecimalField(max_digits=16, decimal_places=6, null=True, blank=True)
    order_qty = models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True)
    delivered_qty = models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True)
    delay_qty = models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True)
    plan_date = models.DateField(null=True, blank=True)
    supplier = models.CharField(max_length=200, blank=True, default="")
    row_no = models.PositiveIntegerField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    changed_import = models.ForeignKey(
        ArrivalImport,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="changed_rows",
    )
    change_kind = models.CharField(max_length=16, blank=True, default="")
    previous_values = models.JSONField(default=dict, blank=True)
    manual_changed_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        ordering = ["row_no", "id"]
        indexes = [
            models.Index(fields=["customer_order_no"], name="arrival_customer_order"),
            models.Index(fields=["po_no"], name="arrival_po_no"),
            models.Index(fields=["part_name"], name="arrival_part_name"),
            models.Index(fields=["supplier"], name="arrival_supplier"),
            models.Index(fields=["status"], name="arrival_status"),
            models.Index(fields=["changed_import"], name="arrival_changed_import"),
        ]


class ArrivalReadState(models.Model):
    """每人最后看过的导入。未读数字是此后各次导入的变化行数之和。"""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="arrival_read_state",
    )
    last_seen_import = models.ForeignKey(
        ArrivalImport,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="seen_by",
    )
    seen_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"read#{self.user_id}"


class ArrivalManualComplete(models.Model):
    """未关联订单的人工确认。按标准化订单号保存，避免导入覆盖来料行时丢失。"""

    norm_no = models.CharField(max_length=64, unique=True)
    confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="arrival_manual_completes",
    )
    confirmed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return self.norm_no
