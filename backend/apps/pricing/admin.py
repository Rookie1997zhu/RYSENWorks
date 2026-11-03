from django.contrib import admin

from apps.pricing.models import ExchangeRateSnapshot, PricingRule, PricingRuleVersion, QuoteDraft


class PricingRuleVersionInline(admin.TabularInline):
    model = PricingRuleVersion
    extra = 0
    readonly_fields = ("version", "is_published", "published_at", "published_by", "created_at")


@admin.register(PricingRule)
class PricingRuleAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "category", "lifecycle", "current_version", "updated_at")
    list_filter = ("category", "lifecycle")
    search_fields = ("name",)
    inlines = [PricingRuleVersionInline]


@admin.register(ExchangeRateSnapshot)
class ExchangeRateSnapshotAdmin(admin.ModelAdmin):
    list_display = ("id", "pair", "rate", "is_active", "captured_at", "business_date", "created_by")
    list_filter = ("is_active", "pair")


@admin.register(QuoteDraft)
class QuoteDraftAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "product_name",
        "category",
        "cost_cny",
        "formula_krw",
        "status",
        "updated_at",
    )
    list_filter = ("status", "category")
    search_fields = ("product_name", "spec_summary")
