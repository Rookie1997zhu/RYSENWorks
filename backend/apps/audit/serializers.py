from rest_framework import serializers

from apps.audit.models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    order_no = serializers.CharField(source="order.order_no", read_only=True, default="")

    class Meta:
        model = AuditLog
        fields = (
            "id",
            "actor",
            "actor_name",
            "action",
            "target_type",
            "target_id",
            "target_label",
            "order",
            "order_no",
            "changes",
            "ip",
            "request_id",
            "created_at",
        )
        read_only_fields = fields


class AuditLogQuerySerializer(serializers.Serializer):
    target_type = serializers.CharField(required=False, allow_blank=True, default="", max_length=40)
    action = serializers.ChoiceField(choices=AuditLog.Action.choices, required=False, allow_blank=True, default="")
    actor = serializers.IntegerField(required=False, allow_null=True, default=None)
    order = serializers.IntegerField(required=False, allow_null=True, default=None)
    search = serializers.CharField(required=False, allow_blank=True, default="")
    days = serializers.IntegerField(required=False, default=30, min_value=1, max_value=365)
