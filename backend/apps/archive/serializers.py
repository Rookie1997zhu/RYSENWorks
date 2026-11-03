from rest_framework import serializers

from apps.archive.models import ArchiveFile, HistoricalOrder, HistoricalQuote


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
    class Meta:
        model = HistoricalQuote
        fields = [
            "id",
            "historical_order_id",
            "source_file_id",
            "product_name",
            "spec_summary",
            "qty",
            "currency",
            "unit_price",
            "quote_date",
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
            "extract_method",
            "reviewed_at",
            "parse_error",
            "updated_at",
        ]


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
