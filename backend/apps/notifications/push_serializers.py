from rest_framework import serializers

from apps.notifications.models import AppPushDevice


class AppPushDeviceRegisterSerializer(serializers.Serializer):
    client_id = serializers.CharField(max_length=128, trim_whitespace=True)
    platform = serializers.ChoiceField(
        choices=AppPushDevice.Platform.choices,
        default=AppPushDevice.Platform.ANDROID,
    )
    app_version = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")

    def validate_client_id(self, value):
        client_id = (value or "").strip()
        if not client_id:
            raise serializers.ValidationError("client_id required")
        return client_id


class AppPushDeviceUnregisterSerializer(serializers.Serializer):
    client_id = serializers.CharField(max_length=128, trim_whitespace=True)

    def validate_client_id(self, value):
        client_id = (value or "").strip()
        if not client_id:
            raise serializers.ValidationError("client_id required")
        return client_id
