from django.conf import settings
from django.db import models
from django.db.models import Max

from apps.orders.upload_paths import stageFileUploadTo, stagePreviewUploadTo


class Order(models.Model):
    class Stage(models.TextChoices):
        ORDER = "order", "订单"
        PURCHASE = "purchase", "采购"
        WAREHOUSE = "warehouse", "仓库"
        PRODUCTION = "production", "生产"
        SHIPPING = "shipping", "出货"
        DONE = "done", "完成"

    class OrderType(models.TextChoices):
        PRODUCTION = "production", "生产单"
        SAMPLE = "sample", "样品单"

    STAGE_FLOW = [
        Stage.ORDER,
        Stage.PURCHASE,
        Stage.WAREHOUSE,
        Stage.PRODUCTION,
        Stage.SHIPPING,
        Stage.DONE,
    ]

    order_no = models.CharField(max_length=32, unique=True)
    name = models.CharField(max_length=200, blank=True, default="")
    customer = models.ForeignKey("catalog.Customer", on_delete=models.PROTECT, related_name="orders")
    customer_seq = models.PositiveIntegerField(null=True, blank=True)
    end_customer = models.ForeignKey(
        "catalog.EndCustomer",
        on_delete=models.PROTECT,
        related_name="orders",
        null=True,
        blank=True,
    )
    requirement = models.TextField(blank=True, default="")
    product = models.ForeignKey(
        "catalog.Product",
        on_delete=models.PROTECT,
        related_name="orders",
        null=True,
        blank=True,
    )
    quantity = models.PositiveIntegerField(null=True, blank=True)
    delivery_date = models.DateField()
    start_date = models.DateField(null=True, blank=True)
    remark = models.TextField(blank=True, default="")
    image_html = models.TextField(blank=True, default="")
    cover_thumb = models.CharField(max_length=512, blank=True, default="")
    current_stage = models.CharField(max_length=20, choices=Stage.choices, default=Stage.ORDER)
    order_type = models.CharField(
        max_length=20,
        choices=OrderType.choices,
        default=OrderType.PRODUCTION,
    )
    # 样品单费用（生产单保持空）
    sample_cost = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    sample_shipping_fee = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    sample_currency = models.CharField(max_length=8, blank=True, default="CNY")
    # 曾逾期粘性标记：一旦交期逾期过则保留，供列表红框（含生产完成后）
    had_delivery_overdue = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_orders"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["-created_at"], name="orders_order_created_desc"),
            models.Index(fields=["delivery_date"], name="orders_order_delivery_date"),
            models.Index(fields=["order_type", "current_stage"], name="orders_order_type_stage"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["customer", "customer_seq"],
                name="uniq_order_customer_seq",
            ),
        ]

    def __str__(self):
        return self.order_no

    @staticmethod
    def allocate_order_no(customer):
        """按客户独立流水分配订单号，形如 12-001；超过 300 继续递增。

        调用方须置于 transaction.atomic() 内，以便 select_for_update 覆盖到建单完成。
        """
        from apps.catalog.models import Customer

        locked = Customer.objects.select_for_update().get(pk=customer.pk)
        last = (
            Order.objects.filter(customer_id=locked.pk)
            .aggregate(m=Max("customer_seq"))
            .get("m")
        )
        seq = int(last or 0) + 1
        order_no = f"{locked.pk}-{seq:03d}"
        return order_no, seq

    def advance(self):
        if self.current_stage == self.Stage.DONE:
            raise ValueError("订单已完成")
        idx = self.STAGE_FLOW.index(self.current_stage)
        self.current_stage = self.STAGE_FLOW[idx + 1]
        self.save(update_fields=["current_stage", "updated_at"])

    def rollback(self):
        if self.current_stage == self.Stage.ORDER:
            raise ValueError("已在首个阶段，无法回档")
        idx = self.STAGE_FLOW.index(self.current_stage)
        self.current_stage = self.STAGE_FLOW[idx - 1]
        self.save(update_fields=["current_stage", "updated_at"])


class OrderStageTransition(models.Model):
    """One stage change recorded from the moment this feature ships. History is not backfilled."""

    class Kind(models.TextChoices):
        CREATE = "create", "新建"
        ADVANCE = "advance", "推进"
        ROLLBACK = "rollback", "回档"

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="stage_transitions")
    from_stage = models.CharField(max_length=20, blank=True, default="")
    to_stage = models.CharField(max_length=20)
    kind = models.CharField(max_length=16, choices=Kind.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="stage_transitions",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(fields=["order", "created_at"], name="stage_order_created"),
            models.Index(fields=["to_stage", "created_at"], name="stage_to_created"),
        ]


class OrderDeliveryChange(models.Model):
    """交货日期变更。只记录功能上线后的改期，不回填历史。"""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="delivery_changes")
    from_date = models.DateField()
    to_date = models.DateField()
    reason = models.CharField(max_length=200)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="delivery_changes",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["order", "created_at"], name="delivery_chg_order_created"),
        ]


class StageAttachment(models.Model):
    class ReviewStatus(models.TextChoices):
        NONE = "none", "无需审核"
        PENDING = "pending", "待审核"
        APPROVED = "approved", "已同意"
        REJECTED = "rejected", "已拒绝"

    class DisplayZone(models.TextChoices):
        PANEL = "panel", "文件区"
        CHAT = "chat", "留言区"
        BOM = "bom", "BOM区"
        PROFORMA = "proforma", "PI区"
        ORDERSHEET = "ordersheet", "Ordersheet区"

    class ConversionStatus(models.TextChoices):
        NOT_REQUIRED = "not_required", "无需转换"
        PENDING = "pending", "待转换"
        PROCESSING = "processing", "转换中"
        DONE = "done", "已完成"
        FAILED = "failed", "转换失败"

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="attachments")
    stage = models.CharField(max_length=20, choices=Order.Stage.choices)
    folder = models.ForeignKey(
        "StageFolder",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="attachments",
    )
    file = models.FileField(upload_to=stageFileUploadTo, max_length=255)
    preview_pdf = models.FileField(upload_to=stagePreviewUploadTo, max_length=255, blank=True, null=True)
    original_name = models.CharField(max_length=255)
    file_size = models.BigIntegerField(null=True, blank=True)
    is_image = models.BooleanField(default=False)
    display_zone = models.CharField(
        max_length=20, choices=DisplayZone.choices, default=DisplayZone.PANEL
    )
    conversion_status = models.CharField(
        max_length=20,
        choices=ConversionStatus.choices,
        default=ConversionStatus.NOT_REQUIRED,
    )
    conversion_error = models.CharField(max_length=500, blank=True, default="")
    review_status = models.CharField(
        max_length=20, choices=ReviewStatus.choices, default=ReviewStatus.NONE
    )
    reject_reason = models.TextField(blank=True, default="")
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_attachments",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="uploaded_attachments"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class StageFolder(models.Model):
    MAX_DEPTH = 10

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="folders")
    stage = models.CharField(max_length=20, choices=Order.Stage.choices)
    name = models.CharField(max_length=100)
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="children",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_folders"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["order", "stage", "parent", "name"],
                name="uniq_stage_folder_sibling_name",
            ),
            models.UniqueConstraint(
                fields=["order", "stage", "name"],
                condition=models.Q(parent__isnull=True),
                name="uniq_stage_folder_root_name",
            ),
        ]

    def __str__(self):
        return f"{self.order_id}:{self.stage}/{self.name}"

    def depth(self) -> int:
        depth = 0
        current = self.parent
        seen = set()
        while current is not None:
            if current.pk in seen:
                break
            seen.add(current.pk)
            depth += 1
            current = current.parent
        return depth


class StageComment(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="comments")
    stage = models.CharField(max_length=20, choices=Order.Stage.choices)
    content = models.TextField()
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="stage_comments"
    )
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="replies",
    )
    mentioned_users = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name="mentioned_in_comments",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [
            models.Index(fields=["order", "parent"], name="stagecomment_order_parent"),
        ]


class OrderMilestone(models.Model):
    class Kind(models.TextChoices):
        CONFIRM_SAMPLE = "confirm_sample", "确认样"
        PRE_PRODUCTION_SAMPLE = "pre_production_sample", "产前样"
        BULK_SAMPLE = "bulk_sample", "大货样"
        CHECKPOINT = "checkpoint", "节点"
        OTHER = "other", "其他"

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="milestones")
    kind = models.CharField(max_length=32, choices=Kind.choices, default=Kind.CONFIRM_SAMPLE)
    date = models.DateField()
    title = models.CharField(max_length=200, blank=True, default="")
    quantity = models.PositiveIntegerField(null=True, blank=True)
    is_done = models.BooleanField(default=False)
    done_at = models.DateField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_milestones"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["date", "id"]
        indexes = [
            models.Index(fields=["order", "date"], name="order_milestone_order_date"),
            models.Index(fields=["date"], name="order_milestone_date"),
        ]

    def __str__(self):
        return f"{self.order_id}:{self.kind}:{self.date}"


class OrderProductionReport(models.Model):
    """生产阶段每日报工。同一天允许多行。只记完成数量。"""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="production_reports")
    work_date = models.DateField()
    completed_qty = models.PositiveIntegerField(default=0)
    remark = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_production_reports",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-work_date", "-id"]
        indexes = [
            models.Index(fields=["order", "work_date"], name="order_prod_report_order_date"),
        ]

    def __str__(self):
        return f"{self.order_id}:{self.work_date}:{self.completed_qty}"


class OrderQualityInspection(models.Model):
    """生产阶段 QC 质检。来料与成品分开记，同一天允许多行。"""

    class Kind(models.TextChoices):
        INCOMING = "incoming", "来料质检"
        FINISHED = "finished", "成品质检"

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="quality_inspections")
    work_date = models.DateField()
    kind = models.CharField(max_length=16, choices=Kind.choices)
    part_name = models.CharField(max_length=200, blank=True, default="")
    inspected_qty = models.PositiveIntegerField(null=True, blank=True)
    defect_qty = models.PositiveIntegerField(default=0)
    remark = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_quality_inspections",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-work_date", "-id"]
        indexes = [
            models.Index(fields=["order", "work_date"], name="order_qc_inspect_order_date"),
        ]

    def __str__(self):
        return f"{self.order_id}:{self.kind}:{self.work_date}"


class PurchasePoExtract(models.Model):
    """Parsed RYSEN purchase-order xlsx attached on purchase stage (panel/bom)."""

    class Status(models.TextChoices):
        PENDING = "pending", "排队中"
        PROCESSING = "processing", "提取中"
        DONE = "done", "已完成"
        FAILED = "failed", "失败"
        SKIPPED_DUPLICATE = "skipped_duplicate", "重复跳过"

    order = models.ForeignKey(
        Order, on_delete=models.CASCADE, related_name="purchase_po_extracts"
    )
    attachment = models.OneToOneField(
        StageAttachment,
        on_delete=models.CASCADE,
        related_name="purchase_po_extract",
    )
    file_sha256 = models.CharField(max_length=64, db_index=True)
    po_no = models.CharField(max_length=80, blank=True, default="")
    supplier_name = models.CharField(max_length=200, blank=True, default="")
    effective_date = models.DateField(null=True, blank=True)
    currency = models.CharField(max_length=16, blank=True, default="")
    payment_term = models.CharField(max_length=120, blank=True, default="")
    pr_no = models.CharField(max_length=80, blank=True, default="")
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    error = models.CharField(max_length=500, blank=True, default="")
    extracted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-id"]
        indexes = [
            models.Index(
                fields=["order", "file_sha256"],
                name="purchase_po_order_sha",
            ),
        ]

    def __str__(self):
        return f"{self.order_id}:{self.po_no or self.attachment_id}:{self.status}"


class PurchasePoLine(models.Model):
    extract = models.ForeignKey(
        PurchasePoExtract, on_delete=models.CASCADE, related_name="lines"
    )
    line_no = models.PositiveIntegerField(default=1)
    product = models.CharField(max_length=300, blank=True, default="")
    description = models.CharField(max_length=500, blank=True, default="")
    attr_text = models.CharField(max_length=200, blank=True, default="")
    supplier_pn = models.CharField(max_length=120, blank=True, default="")
    unit = models.CharField(max_length=40, blank=True, default="")
    quantity = models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True)
    unit_price = models.DecimalField(max_digits=14, decimal_places=6, null=True, blank=True)
    amount = models.DecimalField(max_digits=16, decimal_places=4, null=True, blank=True)
    delivery_date = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["line_no", "id"]

    def __str__(self):
        return f"{self.extract_id}:{self.line_no}:{self.product}"


class PurchaseSamplePriceSheet(models.Model):
    """Order-level sample-price images (above cost extract), stored as rich HTML."""

    order = models.OneToOneField(
        Order, on_delete=models.CASCADE, related_name="purchase_sample_price_sheet"
    )
    supplier_name = models.CharField(max_length=200, blank=True, default="")
    currency = models.CharField(max_length=16, blank=True, default="")
    payment_term = models.CharField(max_length=120, blank=True, default="")
    image_html = models.TextField(blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return f"sample-price:{self.order_id}"


class PurchaseSamplePriceLine(models.Model):
    sheet = models.ForeignKey(
        PurchaseSamplePriceSheet, on_delete=models.CASCADE, related_name="lines"
    )
    line_no = models.PositiveIntegerField(default=1)
    product = models.CharField(max_length=300, blank=True, default="")
    description = models.CharField(max_length=500, blank=True, default="")
    attr_text = models.CharField(max_length=200, blank=True, default="")
    supplier_pn = models.CharField(max_length=120, blank=True, default="")
    unit = models.CharField(max_length=40, blank=True, default="")
    quantity = models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True)
    unit_price = models.DecimalField(max_digits=14, decimal_places=6, null=True, blank=True)
    amount = models.DecimalField(max_digits=16, decimal_places=4, null=True, blank=True)
    delivery_date = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["line_no", "id"]

    def __str__(self):
        return f"{self.sheet_id}:{self.line_no}:{self.product}"


class DocumentSmartImport(models.Model):
    """Order-scoped smart import for Ordersheet, PI, or shipment."""

    class TargetKind(models.TextChoices):
        ORDERSHEET = "ordersheet", "Ordersheet"
        PROFORMA = "proforma", "PI"
        SHIPMENT = "shipment", "出货单"

    class Status(models.TextChoices):
        PENDING = "pending", "排队中"
        PROCESSING = "processing", "识别中"
        READY = "ready", "待核对"
        CONFIRMED = "confirmed", "已确认"
        FAILED = "failed", "失败"
        CANCELLED = "cancelled", "已取消"

    class SourceKind(models.TextChoices):
        STANDARD_XLSX = "standard_xlsx", "标准 Excel"
        HETERO_XLSX = "hetero_xlsx", "异构 Excel"
        TEXT_PDF = "text_pdf", "文字 PDF"
        SCAN_PDF = "scan_pdf", "扫描 PDF"
        MIXED_PDF = "mixed_pdf", "混合 PDF"

    class PairStatus(models.TextChoices):
        NOT_APPLICABLE = "not_applicable", "不适用"
        CREATED = "created", "已创建"
        OVERWRITTEN = "overwritten", "已覆盖"
        SKIPPED_EXISTS = "skipped_exists", "已有跳过"
        SKIPPED_PERMISSION = "skipped_permission", "无权限跳过"

    order = models.ForeignKey(
        "orders.Order", on_delete=models.CASCADE, related_name="document_smart_imports"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="document_smart_imports",
    )
    target_kind = models.CharField(max_length=20, choices=TargetKind.choices)
    source_file = models.FileField(upload_to="document_smart_imports/%Y/%m/")
    original_name = models.CharField(max_length=255, blank=True, default="")
    file_sha256 = models.CharField(max_length=64, db_index=True, blank=True, default="")
    source_kind = models.CharField(
        max_length=20, choices=SourceKind.choices, blank=True, default=""
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    error = models.CharField(max_length=500, blank=True, default="")
    preview = models.JSONField(default=dict, blank=True)
    warnings = models.JSONField(default=list, blank=True)
    ai_calls = models.PositiveIntegerField(default=0)
    result_ordersheet = models.ForeignKey(
        "ordersheets.Ordersheet",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="smart_imports",
    )
    result_proforma = models.ForeignKey(
        "proformas.ProformaInvoice",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="smart_imports",
    )
    result_shipment = models.ForeignKey(
        "logistics.Shipment",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="smart_imports",
    )
    pair_status = models.CharField(
        max_length=32,
        choices=PairStatus.choices,
        default=PairStatus.NOT_APPLICABLE,
    )
    pair_ordersheet = models.ForeignKey(
        "ordersheets.Ordersheet",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="paired_smart_imports",
    )
    pair_proforma = models.ForeignKey(
        "proformas.ProformaInvoice",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="paired_smart_imports",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    extracted_at = models.DateTimeField(null=True, blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-id"]
        indexes = [
            models.Index(
                fields=["order", "target_kind", "status"],
                name="doc_smart_order_kind_status",
            ),
        ]

    def __str__(self):
        return f"DocumentSmartImport#{self.id} {self.target_kind} {self.status}"
