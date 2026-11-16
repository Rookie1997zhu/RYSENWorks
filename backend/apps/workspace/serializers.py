from rest_framework import serializers

from apps.accounts.models import StaffWorkStatus


class StaffWorkStatusUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=StaffWorkStatus.Status.choices)
    note = serializers.CharField(required=False, allow_blank=True, max_length=200, default="")
