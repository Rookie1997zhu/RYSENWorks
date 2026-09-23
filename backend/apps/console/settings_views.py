from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.services import diffValues, recordAudit
from apps.common.permissions import IsAdminRole
from apps.common.response import ok
from apps.common.system_settings import (
    AI_KEY,
    REMINDER_KEY,
    aiConfigPublic,
    reminderConfig,
    updateAiConfig,
    updateReminderConfig,
)
from apps.console.serializers import AiConfigSerializer, ReminderConfigSerializer

AI_AUDIT_FIELDS = ("provider", "model", "weekly_report_enabled", "weekly_report_weekday", "api_key_masked")


class ReminderSettingView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def get(self, request):
        return ok(reminderConfig(), request=request)

    def put(self, request):
        serializer = ReminderConfigSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        before = reminderConfig()
        after = updateReminderConfig(serializer.validated_data, request.user)
        changes = diffValues(before, after)
        if changes:
            recordAudit(request, target_type="system_setting", target_id=REMINDER_KEY, changes=changes, target_label="提醒参数")
        return ok(after, message="已保存", request=request)


class AiSettingView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def get(self, request):
        return ok(aiConfigPublic(), request=request)

    def put(self, request):
        serializer = AiConfigSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        before = aiConfigPublic()
        after = updateAiConfig(serializer.validated_data, request.user)
        # only masked values ever reach the audit log
        changes = diffValues(before, after, AI_AUDIT_FIELDS)
        if serializer.validated_data.get("api_key") or serializer.validated_data.get("clear_api_key"):
            changes["api_key_masked"] = [before["api_key_masked"], after["api_key_masked"]]
        if changes:
            recordAudit(request, target_type="system_setting", target_id=AI_KEY, changes=changes, target_label="AI 服务")
        return ok(after, message="已保存", request=request)
