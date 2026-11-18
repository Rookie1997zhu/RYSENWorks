from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.common.response import fail, ok
from apps.notifications.models import AppPushDevice
from apps.notifications.push_serializers import (
    AppPushDeviceRegisterSerializer,
    AppPushDeviceUnregisterSerializer,
)


class AppPushDeviceView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = AppPushDeviceRegisterSerializer(data=request.data)
        if not serializer.is_valid():
            return fail("VALIDATION_ERROR", "校验失败", errors=serializer.errors, request=request, status=400)

        client_id = serializer.validated_data["client_id"]
        platform = serializer.validated_data["platform"]
        app_version = serializer.validated_data.get("app_version") or ""

        device, _created = AppPushDevice.objects.update_or_create(
            client_id=client_id,
            defaults={
                "user": request.user,
                "platform": platform,
                "app_version": app_version,
                "is_active": True,
            },
        )
        return ok(
            {
                "id": device.id,
                "client_id": device.client_id,
                "platform": device.platform,
                "app_version": device.app_version,
                "is_active": device.is_active,
            },
            message="已注册",
            request=request,
        )

    def delete(self, request):
        # 兼容 query / body
        payload = request.data.copy() if hasattr(request.data, "copy") else dict(request.data or {})
        if "client_id" not in payload and request.query_params.get("client_id"):
            payload["client_id"] = request.query_params.get("client_id")
        serializer = AppPushDeviceUnregisterSerializer(data=payload)
        if not serializer.is_valid():
            return fail("VALIDATION_ERROR", "校验失败", errors=serializer.errors, request=request, status=400)

        client_id = serializer.validated_data["client_id"]
        updated = AppPushDevice.objects.filter(user=request.user, client_id=client_id).update(is_active=False)
        if not updated:
            return fail("NOT_FOUND", "设备不存在", request=request, status=404)
        return ok({"client_id": client_id, "is_active": False}, message="已注销", request=request)
