from django.contrib import admin

from apps.archive.models import ArchiveFile, HistoricalOrder, HistoricalQuote


@admin.register(HistoricalOrder)
class HistoricalOrderAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "customer_folder",
        "order_code",
        "year",
        "category",
        "confidence",
        "oss_ready",
        "batch_id",
        "parse_status",
    )
    list_filter = ("batch_id", "category", "confidence", "oss_ready", "year")
    search_fields = ("order_code", "order_folder", "customer_folder", "customer_name")


@admin.register(ArchiveFile)
class ArchiveFileAdmin(admin.ModelAdmin):
    list_display = ("id", "role", "upload_status", "size", "oss_key")
    list_filter = ("role", "upload_status", "parse_status")
    search_fields = ("oss_key", "original_path", "sha256")


@admin.register(HistoricalQuote)
class HistoricalQuoteAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "product_name",
        "currency",
        "unit_price",
        "qty",
        "extract_confidence",
        "review_status",
        "quote_date",
    )
    list_filter = ("currency", "extract_confidence", "review_status")
    search_fields = ("product_name", "spec_summary")
