from rest_framework import serializers

from apps.bots.models import BotBinding
from apps.bots.services import normalizeStageFlags, validateWebhookUrl
from apps.common.permissions import ALL_WORK_STAGES


class BotBindingSerializer(serializers.ModelSerializer):
    bot_username = serializers.CharField(source="bot_user.username", read_only=True)
    owner_username = serializers.CharField(source="owner_user.username", read_only=True)
    stages = serializers.SerializerMethodField()

    class Meta:
        model = BotBinding
        fields = (
            "id",
            "bot_username",
            "owner_username",
            "notify_webhook_url",
            "mention_notify_enabled",
            "daily_summary_enabled",
            "stage_file_view",
            "stage_upload",
            "is_active",
            "created_at",
            "updated_at",
            "stages",
        )
        read_only_fields = (
            "id",
            "bot_username",
            "owner_username",
            "created_at",
            "updated_at",
            "stages",
        )

    def get_stages(self, obj):
        return sorted(ALL_WORK_STAGES)

    def validate_notify_webhook_url(self, value):
        try:
            return validateWebhookUrl(value or "")
        except ValueError as exc:
            code = str(exc)
            messages = {
                "NOTIFY_WEBHOOK_HTTPS_REQUIRED": "通知 Webhook 仅支持 https",
                "NOTIFY_WEBHOOK_INVALID": "通知 Webhook 地址无效",
                "NOTIFY_WEBHOOK_HOST_BLOCKED": "不允许使用本地或内网 Webhook 地址",
            }
            raise serializers.ValidationError(messages.get(code, "Webhook 无效")) from exc

    def validate_stage_file_view(self, value):
        return normalizeStageFlags(value)

    def validate_stage_upload(self, value):
        return normalizeStageFlags(value)
