from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.analytics.models import BehaviorDailyStat, BehaviorEvent, BehaviorWeeklyReport
from apps.analytics.serializers import (
    BehaviorEventBatchSerializer,
    BehaviorEventListSerializer,
    BehaviorWeeklyReportSerializer,
    EventListQuerySerializer,
    RangeQuerySerializer,
    RankingQuerySerializer,
    WeeklyReportCreateSerializer,
)
from apps.analytics.weekly_report import (
    WeeklyReportNotConfigured,
    enqueueWeeklyReport,
    lastCompletedWeekStart,
    requestWeeklyReport,
)
from apps.analytics.insights import approvalInsights, orderStageInsights, userActivity
from apps.analytics.services import (
    dayBounds,
    overviewForRange,
    rankingForRange,
    recordClientEvents,
)
from apps.common.pagination import StandardPagination
from apps.common.permissions import IsAdminRole, IsNotCustomerRole
from apps.common.response import fail, ok

User = get_user_model()


class BehaviorEventIngestView(APIView):
    """Batch ingestion from the web / miniapp tracker (internal staff only)."""

    permission_classes = [IsAuthenticated, IsNotCustomerRole]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "analytics_ingest"

    def post(self, request):
        serializer = BehaviorEventBatchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        accepted = recordClientEvents(
            request.user, data["session_key"], data["client"], data["events"]
        )
        return ok({"accepted": accepted}, request=request, status=201)


class AnalyticsOverviewView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def get(self, request):
        query = RangeQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        return ok(overviewForRange(query.validated_data["days"]), request=request)


class AnalyticsRankingView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def get(self, request):
        query = RankingQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        params = query.validated_data
        items = rankingForRange(params["days"], params["dimension"], params["sort"], params["limit"])
        if params["dimension"] == BehaviorDailyStat.Dimension.USER:
            ids = [int(item["key"]) for item in items if str(item["key"]).isdigit()]
            names = {
                str(u.id): (u.first_name or u.username)
                for u in User.objects.filter(id__in=ids).only("id", "username", "first_name")
            }
            for item in items:
                item["label"] = names.get(str(item["key"]), str(item["key"]))
        return ok({"items": items}, request=request)


class AnalyticsOrderStageView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def get(self, request):
        query = RangeQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        return ok(orderStageInsights(query.validated_data["days"]), request=request)


class AnalyticsUserActivityView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def get(self, request):
        query = RangeQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        return ok(userActivity(query.validated_data["days"]), request=request)


class AnalyticsApprovalView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def get(self, request):
        query = RangeQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        return ok(approvalInsights(query.validated_data["days"]), request=request)


class WeeklyReportListCreateView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def get(self, request):
        qs = BehaviorWeeklyReport.objects.select_related("created_by")
        paginator = StandardPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        return paginator.get_paginated_response(BehaviorWeeklyReportSerializer(page, many=True).data)

    def post(self, request):
        serializer = WeeklyReportCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        week_start = serializer.validated_data["week_start"] or lastCompletedWeekStart()
        week_start = week_start - timedelta(days=week_start.weekday())
        if week_start > timezone.localdate():
            return fail("ANALYTICS_REPORT_WEEK_INVALID", "不能生成未来周的周报", request=request, status=400)
        existing = BehaviorWeeklyReport.objects.filter(week_start=week_start).first()
        # a pending report older than the job timeout is considered lost and may be requested again
        if (
            existing
            and existing.status == BehaviorWeeklyReport.Status.PENDING
            and existing.updated_at > timezone.now() - timedelta(minutes=10)
        ):
            return fail("ANALYTICS_REPORT_BUSY", "该周周报正在生成中", request=request, status=409)
        try:
            report = requestWeeklyReport(week_start, request.user)
        except WeeklyReportNotConfigured:
            return fail("AI_NOT_CONFIGURED", "请先在系统配置中填写 AI 服务 API Key", request=request, status=400)
        enqueueWeeklyReport(report.id)
        return ok(BehaviorWeeklyReportSerializer(report).data, message="已加入生成队列", request=request, status=202)


class AnalyticsEventListView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def get(self, request):
        query = EventListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        params = query.validated_data
        start, _ = dayBounds(timezone.localdate() - timedelta(days=params["days"] - 1))
        qs = BehaviorEvent.objects.select_related("user").filter(created_at__gte=start)
        if params["event_type"]:
            qs = qs.filter(event_type=params["event_type"])
        if params["user"]:
            qs = qs.filter(user_id=params["user"])
        keyword = params["search"].strip()
        if keyword:
            qs = qs.filter(Q(route__icontains=keyword) | Q(target__icontains=keyword))
        paginator = StandardPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        return paginator.get_paginated_response(BehaviorEventListSerializer(page, many=True).data)
