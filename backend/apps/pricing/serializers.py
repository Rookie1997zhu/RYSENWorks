from rest_framework import serializers

from apps.pricing.models import ExchangeRateSnapshot, PricingCategory, PricingRule, PricingRuleVersion, QuoteDraft


class PricingRuleVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = PricingRuleVersion
        fields = [
            "id",
            "version",
            "markup_rate",
            "cost_basis",
            "priority",
            "effective_from",
            "effective_to",
            "customer",
            "notes",
            "change_reason",
            "is_published",
            "published_at",
            "published_by",
            "created_at",
        ]
        read_only_fields = fields


class PricingRuleListSerializer(serializers.ModelSerializer):
    current_markup_rate = serializers.SerializerMethodField()
    current_version_number = serializers.SerializerMethodField()
    current_priority = serializers.SerializerMethodField()

    class Meta:
        model = PricingRule
        fields = [
            "id",
            "name",
            "category",
            "lifecycle",
            "current_version",
            "current_version_number",
            "current_markup_rate",
            "current_priority",
            "created_at",
            "updated_at",
        ]

    def get_current_markup_rate(self, obj):
        ver = obj.current_version
        return str(ver.markup_rate) if ver else None

    def get_current_version_number(self, obj):
        ver = obj.current_version
        return ver.version if ver else None

    def get_current_priority(self, obj):
        ver = obj.current_version
        return ver.priority if ver else None


class PricingRuleDetailSerializer(PricingRuleListSerializer):
    versions = PricingRuleVersionSerializer(many=True, read_only=True)

    class Meta(PricingRuleListSerializer.Meta):
        fields = PricingRuleListSerializer.Meta.fields + ["versions", "created_by"]


class PricingRuleWriteSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200)
    category = serializers.ChoiceField(choices=PricingCategory.choices)
    markup_rate = serializers.DecimalField(max_digits=8, decimal_places=4)
    cost_basis = serializers.ChoiceField(
        choices=PricingRuleVersion.CostBasis.choices,
        default=PricingRuleVersion.CostBasis.BOM_CNY,
        required=False,
    )
    priority = serializers.IntegerField(min_value=1, default=100, required=False)
    effective_from = serializers.DateField(required=False, allow_null=True)
    effective_to = serializers.DateField(required=False, allow_null=True)
    customer = serializers.IntegerField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    change_reason = serializers.CharField(required=False, allow_blank=True, default="")

    def validate_markup_rate(self, value):
        if value < 0 or value > 5:
            raise serializers.ValidationError("加成率须在 0～5 之间（例如 0.38 表示 38%）")
        return value


class PublishRuleSerializer(serializers.Serializer):
    change_reason = serializers.CharField(required=False, allow_blank=True, default="")


class ExchangeRateSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExchangeRateSnapshot
        fields = [
            "id",
            "pair",
            "rate",
            "source",
            "captured_at",
            "business_date",
            "is_active",
            "notes",
            "created_by",
            "created_at",
        ]
        read_only_fields = ["id", "source", "created_by", "created_at", "is_active"]


class ExchangeRateCreateSerializer(serializers.Serializer):
    rate = serializers.DecimalField(max_digits=18, decimal_places=6)
    captured_at = serializers.DateTimeField(required=False)
    business_date = serializers.DateField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    activate = serializers.BooleanField(default=True)

    def validate_rate(self, value):
        if value <= 0:
            raise serializers.ValidationError("汇率必须为正数")
        return value


class QuoteDraftBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = QuoteDraft
        fields = [
            "id",
            "product_name",
            "spec_summary",
            "qty",
            "category",
            "customer",
            "cost_cny",
            "cost_date",
            "markup_rate",
            "fx_rate_cny_krw",
            "formula_krw",
            "ai_suggested_krw",
            "ai_confidence",
            "ai_status",
            "status",
            "created_at",
            "updated_at",
        ]


class QuoteDraftDetailSerializer(serializers.ModelSerializer):
    class Meta:
        model = QuoteDraft
        fields = [
            "id",
            "product_name",
            "spec_summary",
            "qty",
            "category",
            "customer",
            "cost_cny",
            "cost_date",
            "source_quote",
            "primary_source_quote",
            "pricing_rule_version",
            "markup_rate",
            "fx_snapshot",
            "fx_rate_cny_krw",
            "formula_krw",
            "calc_payload",
            "ai_suggested_krw",
            "ai_confidence",
            "ai_rationale",
            "ai_payload",
            "ai_status",
            "status",
            "review_notes",
            "approved_by",
            "approved_at",
            "created_by",
            "created_at",
            "updated_at",
        ]


class QuoteCalculateSerializer(serializers.Serializer):
    cost_cny = serializers.DecimalField(max_digits=18, decimal_places=4)
    category = serializers.ChoiceField(choices=PricingCategory.choices)
    customer = serializers.IntegerField(required=False, allow_null=True)
    fx_snapshot_id = serializers.IntegerField(required=False, allow_null=True)
    product_name = serializers.CharField(required=False, allow_blank=True, default="")
    spec_summary = serializers.CharField(required=False, allow_blank=True, default="")
    qty = serializers.DecimalField(max_digits=18, decimal_places=4, required=False, allow_null=True)
    cost_date = serializers.DateField(required=False, allow_null=True)
    source_quote = serializers.IntegerField(required=False, allow_null=True)


class QuoteDraftWriteSerializer(QuoteCalculateSerializer):
    with_ai = serializers.BooleanField(required=False, default=False)


class QuoteSuggestSerializer(QuoteCalculateSerializer):
    pass


class QuoteReviewSerializer(serializers.Serializer):
    review_notes = serializers.CharField(required=False, allow_blank=True, default="")
