from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.accounts.models import StaffWorkStatus, User
from apps.common.permissions import IsNotCustomerRole
from apps.common.response import fail, ok
from apps.workspace.serializers import StaffWorkStatusUpdateSerializer
from apps.workspace.staff_status import INTERNAL_ROLES, buildStaffStatusList
from apps.workspace.weather import fetchDongguanWeather

UserModel = get_user_model()


class WorkspaceWeatherView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def get(self, request):
        data = fetchDongguanWeather(today=timezone.localdate())
        return ok(data, request=request)


class WorkspaceStaffStatusListView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def get(self, request):
        items = buildStaffStatusList(today=timezone.localdate())
        return ok({"as_of": timezone.localdate().isoformat(), "items": items}, request=request)


class WorkspaceStaffStatusDetailView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def patch(self, request, user_id: int):
        target = get_object_or_404(UserModel, pk=user_id, is_active=True)
        if target.role not in INTERNAL_ROLES:
            return fail("VALIDATION_ERROR", "仅可设置内部员工状态", request=request, status=400)

        is_admin = getattr(request.user, "role", None) == User.Role.ADMIN
        if request.user.id != target.id and not is_admin:
            return fail("FORBIDDEN", "只能修改本人工作状态", request=request, status=403)

        ser = StaffWorkStatusUpdateSerializer(data=request.data)
        if not ser.is_valid():
            return fail(
                "VALIDATION_ERROR",
                "校验失败",
                errors=ser.errors,
                request=request,
                status=400,
            )

        row, _created = StaffWorkStatus.objects.get_or_create(user=target)
        row.status = ser.validated_data["status"]
        row.note = ser.validated_data.get("note", "") or ""
        row.updated_by = request.user
        row.save(update_fields=["status", "note", "updated_by", "updated_at"])

        return ok(
            {
                "user_id": target.id,
                "work_status": row.status,
                "work_note": row.note,
            },
            request=request,
        )
