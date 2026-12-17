from datetime import date

from django.contrib.auth import get_user_model
from django.db.models import Min
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.accounts.models import StaffWorkStatus, User
from apps.common.permissions import IsNotCustomerRole
from apps.common.response import fail, ok
from apps.workspace.serializers import StaffWorkStatusUpdateSerializer
from apps.workspace.staff_status import INTERNAL_ROLES, buildStaffStatusList
from apps.workspace.exchange import fetchCnyKrw
from apps.workspace.models import WeatherDaily
from apps.workspace.weather_history import LOCATION, getDay, serializeDay
from apps.workspace.weather import fetchDongguanWeather

UserModel = get_user_model()


class WorkspaceWeatherView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def get(self, request):
        data = fetchDongguanWeather(today=timezone.localdate())
        return ok(data, request=request)


MAX_HISTORY_RANGE_DAYS = 366


def _parseDate(raw):
    try:
        return date.fromisoformat(raw or "")
    except ValueError:
        return None


class WorkspaceWeatherHistoryView(APIView):
    """历史天气：?date= 取某一天；?from=&to= 取一段（给以后做分析/导出用）。"""

    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def get(self, request):
        today = timezone.localdate()
        first_date = WeatherDaily.objects.filter(location=LOCATION).aggregate(first=Min("date"))["first"]
        meta = {"first_date": first_date.isoformat() if first_date else None, "as_of": today.isoformat()}
        params = request.query_params

        if params.get("from") or params.get("to"):
            start, end = _parseDate(params.get("from")), _parseDate(params.get("to"))
            if not start or not end or start > end:
                return fail("VALIDATION_ERROR", "日期区间不正确", request=request, status=400)
            if (end - start).days + 1 > MAX_HISTORY_RANGE_DAYS:
                return fail("VALIDATION_ERROR", f"一次最多查 {MAX_HISTORY_RANGE_DAYS} 天", request=request, status=400)
            rows = WeatherDaily.objects.filter(location=LOCATION, date__gte=start, date__lte=end)
            return ok({**meta, "days": [serializeDay(r) for r in rows]}, request=request)

        day = _parseDate(params.get("date"))
        if not day:
            return fail("VALIDATION_ERROR", "请提供正确的日期（YYYY-MM-DD）", request=request, status=400)
        if day > today:
            return fail("VALIDATION_ERROR", "不能查询未来的日期", request=request, status=400)
        found = getDay(day, today=today)
        return ok({**meta, "available": found is not None, "day": found}, request=request)


class WorkspaceExchangeRateView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def get(self, request):
        return ok(fetchCnyKrw(), request=request)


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
