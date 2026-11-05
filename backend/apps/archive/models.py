from django.db import models


class HistoricalOrder(models.Model):
    class ParseStatus(models.TextChoices):
        METADATA_ONLY = "metadata_only", "Metadata only"
        PENDING_EXTRACT = "pending_extract", "Pending extract"
        EXTRACTED = "extracted", "Extracted"
        EXTRACT_PARTIAL = "extract_partial", "Extract partial"
        EXTRACT_FAILED = "extract_failed", "Extract failed"

    class Confidence(models.TextChoices):
        HIGH = "high", "High"
        LOW = "low", "Low"

    customer_folder = models.CharField(max_length=200, db_index=True)
    customer_name = models.CharField(max_length=200, blank=True, default="")
    customer = models.ForeignKey(
        "catalog.Customer",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="historical_orders",
    )
    year = models.PositiveIntegerField(null=True, blank=True, db_index=True)
    order_folder = models.CharField(max_length=500)
    order_code = models.CharField(max_length=120, db_index=True)
    product_name = models.CharField(max_length=300, blank=True, default="")
    sibling_group = models.CharField(max_length=120, blank=True, default="")
    flags = models.CharField(max_length=200, blank=True, default="")
    category = models.CharField(max_length=64, blank=True, default="", db_index=True)
    confidence = models.CharField(
        max_length=16,
        choices=Confidence.choices,
        blank=True,
        default="",
        db_index=True,
    )
    cross_customer_ref_ok = models.BooleanField(default=True)
    zip_policy = models.CharField(max_length=64, blank=True, default="")
    oss_ready = models.BooleanField(default=False)
    primary_quote_path = models.TextField(blank=True, default="")
    cost_paths = models.TextField(blank=True, default="")
    reviewer = models.CharField(max_length=100, blank=True, default="")
    reviewed_at = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True, default="")
    batch_id = models.CharField(max_length=32, blank=True, default="", db_index=True)
    parse_status = models.CharField(
        max_length=32,
        choices=ParseStatus.choices,
        default=ParseStatus.METADATA_ONLY,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-year", "customer_folder", "order_code"]
        constraints = [
            models.UniqueConstraint(
                fields=["customer_folder", "order_folder"],
                name="archive_historicalorder_folder_uniq",
            )
        ]
        indexes = [
            models.Index(fields=["customer_folder", "year"]),
            models.Index(fields=["order_code", "customer_folder"]),
        ]

    def __str__(self):
        return f"{self.customer_folder}/{self.order_code}"


class ArchiveFile(models.Model):
    class UploadStatus(models.TextChoices):
        UPLOADED = "uploaded", "Uploaded"
        MISSING = "missing", "Missing"
        PENDING = "pending", "Pending"

    class ParseStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        METADATA_ONLY = "metadata_only", "Metadata only"
        EXTRACTED = "extracted", "Extracted"
        FAILED = "failed", "Failed"

    class ReviewStatus(models.TextChoices):
        UNREVIEWED = "unreviewed", "Unreviewed"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    class Role(models.TextChoices):
        PRIMARY_QUOTE = "primary_quote", "Primary quote"
        COST = "cost", "Cost"
        OTHER = "other", "Other"

    historical_order = models.ForeignKey(
        HistoricalOrder,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="files",
    )
    customer = models.ForeignKey(
        "catalog.Customer",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="archive_files",
    )
    oss_key = models.CharField(max_length=1024, unique=True)
    original_path = models.TextField(blank=True, default="")
    sha256 = models.CharField(max_length=64, blank=True, default="")
    size = models.BigIntegerField(default=0)
    mime = models.CharField(max_length=128, blank=True, default="")
    upload_status = models.CharField(
        max_length=16,
        choices=UploadStatus.choices,
        default=UploadStatus.PENDING,
        db_index=True,
    )
    parse_status = models.CharField(
        max_length=32,
        choices=ParseStatus.choices,
        default=ParseStatus.METADATA_ONLY,
    )
    review_status = models.CharField(
        max_length=16,
        choices=ReviewStatus.choices,
        default=ReviewStatus.UNREVIEWED,
    )
    role = models.CharField(
        max_length=32,
        choices=Role.choices,
        default=Role.OTHER,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["oss_key"]
        indexes = [
            models.Index(fields=["historical_order", "role"]),
            models.Index(fields=["upload_status", "role"]),
        ]

    def __str__(self):
        return self.oss_key

    @property
    def isXlsx(self) -> bool:
        name = (self.oss_key or self.original_path or "").replace("\\", "/").lower()
        return name.endswith(".xlsx")


class HistoricalQuote(models.Model):
    class Currency(models.TextChoices):
        CNY = "CNY", "CNY"
        KRW = "KRW", "KRW"
        UNKNOWN = "UNKNOWN", "Unknown"

    class ExtractConfidence(models.TextChoices):
        HIGH = "high", "High"
        MEDIUM = "medium", "Medium"
        LOW = "low", "Low"

    class ReviewStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    class LineType(models.TextChoices):
        PRODUCT = "product", "Product"
        PRODUCTION = "production", "Production"
        MOLD = "mold", "Mold"
        SAMPLE = "sample", "Sample"
        JIG = "jig", "Jig"
        REWORK = "rework", "Rework"
        OTHER_FEE = "other_fee", "Other fee"

    historical_order = models.ForeignKey(
        HistoricalOrder,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="quotes",
    )
    source_file = models.ForeignKey(
        ArchiveFile,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="quotes",
    )
    product_name = models.CharField(max_length=300, blank=True, default="")
    fee_label = models.CharField(max_length=200, blank=True, default="")
    line_type = models.CharField(
        max_length=16,
        choices=LineType.choices,
        blank=True,
        default="",
        db_index=True,
    )
    spec_summary = models.CharField(max_length=500, blank=True, default="")
    qty = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    currency = models.CharField(
        max_length=16,
        choices=Currency.choices,
        default=Currency.UNKNOWN,
        db_index=True,
    )
    unit_price = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    quote_date = models.DateField(null=True, blank=True)
    image_oss_key = models.CharField(max_length=500, blank=True, default="")
    extract_confidence = models.CharField(
        max_length=16,
        choices=ExtractConfidence.choices,
        default=ExtractConfidence.LOW,
        db_index=True,
    )
    extract_method = models.CharField(max_length=32, default="rules_v1")
    raw_payload = models.JSONField(default=dict, blank=True)
    review_status = models.CharField(
        max_length=16,
        choices=ReviewStatus.choices,
        default=ReviewStatus.PENDING,
        db_index=True,
    )
    reviewed_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_historical_quotes",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_notes = models.TextField(blank=True, default="")
    parse_error = models.CharField(max_length=200, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-id"]
        indexes = [
            models.Index(fields=["historical_order", "review_status"]),
            models.Index(fields=["source_file", "review_status"]),
            models.Index(fields=["extract_confidence", "review_status"]),
        ]

    def __str__(self):
        return f"quote#{self.id} {self.product_name or self.spec_summary}"
