import logging

from rest_framework.permissions import IsAuthenticated
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.audit.models import AuditLog
from apps.audit.services import recordAudit
from apps.common.pagination import StandardPagination
from apps.common.permissions import IsAdminRole
from apps.common.response import fail, ok
from apps.console.models import ReleaseJob
from apps.console.release import agentOnline, cancelReleaseJob, createReleaseJob
from apps.console.serializers import ReleaseCreateSerializer, ReleaseJobDetailSerializer, ReleaseJobSerializer

logger = logging.getLogger(__name__)


class ReleaseListCreateView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]
    throttle_scope = "release_create"

    def get_throttles(self):
        if self.request.method == "POST":
            return [ScopedRateThrottle()]
        return []

    def get(self, request):
        queryset = ReleaseJob.objects.select_related("requested_by").order_by("-created_at", "-id")
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        payload = ReleaseJobSerializer(page, many=True).data
        response = paginator.get_paginated_response(payload)
        response.data["data"]["agent_online"] = agentOnline()
        return response

    def post(self, request):
        serializer = ReleaseCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        target = serializer.validated_data["target"]
        password = serializer.validated_data["password"]
        if not request.user.check_password(password):
            recordAudit(
                request,
                target_type="release_job",
                target_id="",
                action=AuditLog.Action.UPDATE,
                changes={"result": [None, "password_invalid"], "target": [None, target]},
                target_label="版本发布",
            )
            logger.info("release password rejected user=%s target=%s", request.user.id, target)
            return fail("RELEASE_PASSWORD_INVALID", "密码不正确", request=request, status=400)
        job, error_code = createReleaseJob(target=target, user=request.user)
        if error_code:
            return fail(error_code, "已有发布任务正在进行", request=request, status=409)
        recordAudit(
            request,
            target_type="release_job",
            target_id=job.id,
            action=AuditLog.Action.CREATE,
            changes={"target": [None, job.target], "status": [None, job.status]},
            target_label="版本发布",
        )
        return ok(ReleaseJobDetailSerializer(job).data, message="已提交发布", request=request, status=201)


class ReleaseDetailView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def get(self, request, job_id):
        job = ReleaseJob.objects.select_related("requested_by").filter(pk=job_id).first()
        if job is None:
            return fail("NOT_FOUND", "发布任务不存在", request=request, status=404)
        return ok(ReleaseJobDetailSerializer(job).data, request=request)


class ReleaseCancelView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def post(self, request, job_id):
        job, error_code = cancelReleaseJob(job_id)
        if error_code == "NOT_FOUND":
            return fail("NOT_FOUND", "发布任务不存在", request=request, status=404)
        if error_code:
            return fail(error_code, "只能取消尚未开始的发布", request=request, status=409)
        recordAudit(
            request,
            target_type="release_job",
            target_id=job.id,
            action=AuditLog.Action.UPDATE,
            changes={"status": [ReleaseJob.Status.PENDING, ReleaseJob.Status.CANCELLED]},
            target_label="版本发布",
        )
        return ok(ReleaseJobDetailSerializer(job).data, message="已取消", request=request)
