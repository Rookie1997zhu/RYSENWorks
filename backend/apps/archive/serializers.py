from decimal import Decimal

from django.core.files.storage import default_storage
from rest_framework import serializers

from apps.archive.models import ArchiveFile, HistoricalOrder, HistoricalQuote
from apps.common.oss_storage import isOssStorage


def quoteLineAmount(quote) -> str | None:
    qty = getattr(quote, "qty", None)
    unit_price = getattr(quote, "unit_price", None)
    if qty is None or unit_price is None:
        return None
    return str(qty * unit_price)


def quoteOrderTotals(quotes) -> list[dict]:
    """Sum qty*unit_price per currency; skip rows missing qty or unit_price."""
    buckets: dict[str, Decimal] = {}
    for quote in quotes:
        qty = getattr(quote, "qty", None)
        unit_price = getattr(quote, "unit_price", None)
        if qty is None or unit_price is None:
            continue
        currency = (getattr(quote, "currency", None) or "UNKNOWN").strip() or "UNKNOWN"
        buckets[currency] = buckets.get(currency, Decimal("0")) + (qty * unit_price)
    return [{"currency": code, "amount": str(amount)} for code, amount in sorted(buckets.items())]


class ArchiveFileBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = ArchiveFile
        fields = [
            "id",
            "oss_key",
            "original_path",
            "size",
            "mime",
            "upload_status",
            "parse_status",
            "review_status",
            "role",
            "historical_order_id",
            "customer_id",
        ]
        read_only_fields = fields


class HistoricalQuoteBriefSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()
    order_code = serializers.SerializerMethodField()
    order_product_name = serializers.SerializerMethodField()
    line_amount = serializers.SerializerMethodField()

    class Meta:
        model = HistoricalQuote
        fields = [
            "id",
            "historical_order_id",
            "source_file_id",
            "order_code",
            "order_product_name",
            "product_name",
            "fee_label",
            "line_type",
            "spec_summary",
            "qty",
            "currency",
            "unit_price",
            "line_amount",
            "quote_date",
            "image_oss_key",
            "image_url",
            "extract_confidence",
            "extract_method",
            "review_status",
            "reviewed_at",
            "review_notes",
            "parse_error",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "historical_order_id",
            "source_file_id",
            "order_code",
            "order_product_name",
            "line_amount",
            "image_oss_key",
            "image_url",
            "extract_method",
            "reviewed_at",
            "parse_error",
            "updated_at",
        ]

    def get_image_url(self, obj) -> str:
        key = (getattr(obj, "image_oss_key", None) or "").strip()
        if not key:
            return ""
        try:
            if isOssStorage() and hasattr(default_storage, "generateSignedUrl"):
                return default_storage.generateSignedUrl(key) or ""
        except Exception:
            return ""
        return ""

    def get_order_code(self, obj) -> str:
        order = getattr(obj, "historical_order", None)
        return (getattr(order, "order_code", None) or "") if order else ""

    def get_order_product_name(self, obj) -> str:
        order = getattr(obj, "historical_order", None)
        return (getattr(order, "product_name", None) or "") if order else ""

    def get_line_amount(self, obj) -> str | None:
        return quoteLineAmount(obj)


class HistoricalQuoteOrderGroupSerializer(serializers.Serializer):
    historical_order_id = serializers.IntegerField()
    order_code = serializers.CharField(allow_blank=True)
    order_product_name = serializers.CharField(allow_blank=True)
    quote_count = serializers.IntegerField()
    totals = serializers.ListField(child=serializers.DictField(), allow_empty=True)
    quotes = HistoricalQuoteBriefSerializer(many=True)


class HistoricalQuoteDetailSerializer(HistoricalQuoteBriefSerializer):
    raw_payload = serializers.JSONField(read_only=True)

    class Meta(HistoricalQuoteBriefSerializer.Meta):
        fields = HistoricalQuoteBriefSerializer.Meta.fields + ["raw_payload", "reviewed_by_id"]
        read_only_fields = HistoricalQuoteBriefSerializer.Meta.read_only_fields + [
            "raw_payload",
            "reviewed_by_id",
        ]


class HistoricalQuoteUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = HistoricalQuote
        fields = [
            "product_name",
            "fee_label",
            "line_type",
            "spec_summary",
            "qty",
            "currency",
            "unit_price",
            "quote_date",
            "extract_confidence",
            "review_notes",
        ]


class HistoricalQuoteBulkSerializer(serializers.Serializer):
    ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=False,
        max_length=200,
    )
    review_notes = serializers.CharField(required=False, allow_blank=True, default="")


class HistoricalOrderListSerializer(serializers.ModelSerializer):
    customer_matched = serializers.SerializerMethodField()
    primary_quote_file_id = serializers.IntegerField(read_only=True, allow_null=True)
    file_count = serializers.IntegerField(read_only=True)
    quote_count = serializers.IntegerField(read_only=True, required=False)

    class Meta:
        model = HistoricalOrder
        fields = [
            "id",
            "customer_folder",
            "customer_name",
            "customer_id",
            "customer_matched",
            "year",
            "order_folder",
            "order_code",
            "product_name",
            "sibling_group",
            "flags",
            "category",
            "confidence",
            "cross_customer_ref_ok",
            "zip_policy",
            "oss_ready",
            "primary_quote_path",
            "batch_id",
            "parse_status",
            "reviewer",
            "reviewed_at",
            "notes",
            "file_count",
            "quote_count",
            "primary_quote_file_id",
            "updated_at",
        ]
        read_only_fields = fields

    def get_customer_matched(self, obj):
        return bool(obj.customer_id)


class HistoricalOrderDetailSerializer(HistoricalOrderListSerializer):
    files = ArchiveFileBriefSerializer(many=True, read_only=True)
    quotes = HistoricalQuoteBriefSerializer(many=True, read_only=True)
    cost_paths = serializers.CharField(read_only=True)

    class Meta(HistoricalOrderListSerializer.Meta):
        fields = HistoricalOrderListSerializer.Meta.fields + ["cost_paths", "files", "quotes"]


class BulkExtractSerializer(serializers.Serializer):
    batch_id = serializers.CharField(required=False, allow_blank=True, default="")
    confidence = serializers.CharField(required=False, allow_blank=True, default="")
    limit = serializers.IntegerField(required=False, min_value=1, max_value=500, default=50)
