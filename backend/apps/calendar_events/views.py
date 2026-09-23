from django.shortcuts import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.calendar_events.models import CalendarHoliday
from apps.calendar_events.serializers import (
    CalendarHolidayQuerySerializer,
    CalendarHolidaySerializer,
    CalendarHolidayWriteSerializer,
    HolidaySyncSerializer,
)
from apps.calendar_events.sync_service import ensure_years_synced, sync_year
from apps.common.permissions import RequirePermission
from apps.common.response import fail, ok


class CalendarHolidayListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        query = CalendarHolidayQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        qs = CalendarHoliday.objects.all()
        from_date = query.validated_data.get("from_date")
        to_date = query.validated_data.get("to_date")
        include_hidden = query.validated_data.get("include_hidden")
        if from_date:
            qs = qs.filter(date__gte=from_date)
        if to_date:
            qs = qs.filter(date__lte=to_date)
        if not include_hidden:
            qs = qs.filter(is_hidden=False)

        years = set()
        if from_date:
            years.add(from_date.year)
        if to_date:
            years.add(to_date.year)
        if years:
            ensure_years_synced(years)

        data = CalendarHolidaySerializer(qs, many=True).data
        return ok(data, request=request)


class CalendarHolidayDetailView(APIView):
    permission_classes = [IsAuthenticated, RequirePermission]
    permission_code = "holiday.manage"

    def patch(self, request, holiday_id):
        holiday = get_object_or_404(CalendarHoliday, pk=holiday_id)
        serializer = CalendarHolidayWriteSerializer(holiday, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        for field, value in serializer.validated_data.items():
            setattr(holiday, field, value)
        holiday.source = CalendarHoliday.Source.MANUAL
        holiday.is_admin_override = True
        holiday.updated_by = request.user
        holiday.save()
        return ok(CalendarHolidaySerializer(holiday).data, message="已更新", request=request)

    def delete(self, request, holiday_id):
        holiday = get_object_or_404(CalendarHoliday, pk=holiday_id)
        holiday.is_hidden = True
        holiday.is_admin_override = True
        holiday.updated_by = request.user
        holiday.save(update_fields=["is_hidden", "is_admin_override", "updated_by", "updated_at"])
        return ok({}, message="已隐藏", request=request)


class CalendarHolidayCreateView(APIView):
    permission_classes = [IsAuthenticated, RequirePermission]
    permission_code = "holiday.manage"

    def post(self, request):
        serializer = CalendarHolidayWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        date_val = serializer.validated_data["date"]
        if CalendarHoliday.objects.filter(date=date_val).exists():
            return fail(
                "CALENDAR_HOLIDAY_EXISTS",
                "该日期已存在节假日记录",
                errors={"date": "重复"},
                request=request,
                status=409,
            )
        holiday = CalendarHoliday.objects.create(
            date=date_val,
            name=serializer.validated_data["name"],
            day_type=serializer.validated_data["day_type"],
            is_hidden=serializer.validated_data.get("is_hidden", False),
            source=CalendarHoliday.Source.MANUAL,
            is_admin_override=True,
            updated_by=request.user,
        )
        return ok(CalendarHolidaySerializer(holiday).data, message="已创建", request=request, status=201)


class CalendarHolidaySyncView(APIView):
    permission_classes = [IsAuthenticated, RequirePermission]
    permission_code = "holiday.manage"

    def post(self, request):
        serializer = HolidaySyncSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        year = serializer.validated_data["year"]
        try:
            result = sync_year(year, force=True)
        except Exception as exc:
            return fail("CALENDAR_SYNC_FAILED", str(exc)[:200], request=request, status=502)
        return ok(result, message="同步完成", request=request)
