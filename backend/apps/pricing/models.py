from django.conf import settings
from django.db import models


class PricingCategory(models.TextChoices):
    GENERAL_BOM = "general_bom", "General BOM"
    PVC = "pvc", "PVC"
    PCB = "pcb", "PCB"


class PricingRule(models.Model):
    class Lifecycle(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        DISABLED = "disabled", "Disabled"

    name = models.CharField(max_length=200)
    category = models.CharField(max_length=32, choices=PricingCategory.choices, db_index=True)
    lifecycle = models.CharField(
        max_length=16,
        choices=Lifecycle.choices,
        default=Lifecycle.DRAFT,
        db_index=True,
    )
    current_version = models.ForeignKey(
        "PricingRuleVersion",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="pricing_rules_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["category", "name", "id"]

    def __str__(self):
        return f"{self.name} ({self.category})"


class PricingRuleVersion(models.Model):
    class CostBasis(models.TextChoices):
        BOM_CNY = "bom_cny", "BOM CNY"
        PURCHASE_CNY = "purchase_cny", "Purchase CNY"
        OTHER = "other", "Other"

    rule = models.ForeignKey(PricingRule, on_delete=models.CASCADE, related_name="versions")
    version = models.PositiveIntegerField()
    markup_rate = models.DecimalField(max_digits=8, decimal_places=4)
    cost_basis = models.CharField(
        max_length=32,
        choices=CostBasis.choices,
        default=CostBasis.BOM_CNY,
    )
    priority = models.PositiveIntegerField(default=100)
    effective_from = models.DateField(null=True, blank=True)
    effective_to = models.DateField(null=True, blank=True)
    customer = models.ForeignKey(
        "catalog.Customer",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="pricing_rule_versions",
    )
    notes = models.TextField(blank=True, default="")
    change_reason = models.CharField(max_length=500, blank=True, default="")
    is_published = models.BooleanField(default=False, db_index=True)
    published_at = models.DateTimeField(null=True, blank=True)
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="pricing_rule_versions_published",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-version", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["rule", "version"], name="pricing_rule_version_uniq"),
        ]
        indexes = [
            models.Index(fields=["is_published", "priority"]),
        ]

    def __str__(self):
        return f"{self.rule_id}#v{self.version}"


class ExchangeRateSnapshot(models.Model):
    class Pair(models.TextChoices):
        CNY_KRW = "CNY_KRW", "CNY→KRW"

    class Source(models.TextChoices):
        MANUAL = "manual", "Manual"

    pair = models.CharField(max_length=16, choices=Pair.choices, default=Pair.CNY_KRW, db_index=True)
    rate = models.DecimalField(max_digits=18, decimal_places=6)
    source = models.CharField(max_length=16, choices=Source.choices, default=Source.MANUAL)
    captured_at = models.DateTimeField()
    business_date = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    notes = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="fx_snapshots_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-captured_at", "-id"]

    def __str__(self):
        return f"{self.pair}={self.rate} active={self.is_active}"


class QuoteDraft(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PENDING_APPROVAL = "pending_approval", "Pending approval"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    class AiStatus(models.TextChoices):
        SKIPPED = "skipped", "Skipped"
        OK = "ok", "OK"
        BLOCKED = "blocked", "Blocked"
        UNAVAILABLE = "unavailable", "Unavailable"

    product_name = models.CharField(max_length=300, blank=True, default="")
    spec_summary = models.CharField(max_length=500, blank=True, default="")
    qty = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    category = models.CharField(max_length=32, choices=PricingCategory.choices, db_index=True)
    customer = models.ForeignKey(
        "catalog.Customer",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="quote_drafts",
    )
    cost_cny = models.DecimalField(max_digits=18, decimal_places=4)
    cost_date = models.DateField(null=True, blank=True)
    source_quote = models.ForeignKey(
        "archive.HistoricalQuote",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="quote_drafts",
    )
    pricing_rule_version = models.ForeignKey(
        PricingRuleVersion,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="quote_drafts",
    )
    markup_rate = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)
    fx_snapshot = models.ForeignKey(
        ExchangeRateSnapshot,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="quote_drafts",
    )
    fx_rate_cny_krw = models.DecimalField(max_digits=18, decimal_places=6, null=True, blank=True)
    formula_krw = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    calc_payload = models.JSONField(default=dict, blank=True)
    primary_source_quote = models.ForeignKey(
        "archive.HistoricalQuote",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="quote_drafts_as_primary",
    )
    ai_suggested_krw = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    ai_confidence = models.CharField(max_length=16, blank=True, default="none")
    ai_rationale = models.TextField(blank=True, default="")
    ai_payload = models.JSONField(default=dict, blank=True)
    ai_status = models.CharField(
        max_length=16,
        choices=AiStatus.choices,
        default=AiStatus.SKIPPED,
        db_index=True,
    )
    status = models.CharField(
        max_length=32,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
    )
    review_notes = models.TextField(blank=True, default="")
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="quote_drafts_approved",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="quote_drafts_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-id"]
        indexes = [
            models.Index(fields=["status", "category"]),
            models.Index(fields=["ai_status", "status"], name="pricing_quo_ai_stat_idx"),
        ]

    def __str__(self):
        return f"QuoteDraft#{self.pk} {self.category} {self.status}"
