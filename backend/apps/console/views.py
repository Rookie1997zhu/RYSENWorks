import logging

from django.conf import settings
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.common.permissions import IsAdminRole
from apps.common.response import fail, ok
from apps.console.metrics import containerStats
from apps.console.release import agentOnline
from apps.console.services import (
    DocumentRetryError,
    documentFailures,
    failedJobs,
    healthOverview,
    hostResources,
    queueOverview,
    requeueFailedJob,
    retryDocumentGeneration,
)

logger = logging.getLogger(__name__)


class ConsoleAdminView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]


def _queueUnavailable(request, exc):
    logger.exception("console rq access failed")
    return fail(
        "CONSOLE_QUEUE_UNAVAILABLE",
        f"任务队列不可用：{type(exc).__name__}",
        request=request,
        status=503,
    )


class MonitorHealthView(ConsoleAdminView):
    def get(self, request):
        return ok(healthOverview(), request=request)


class MonitorResourcesView(ConsoleAdminView):
    def get(self, request):
        online = agentOnline()
        stats = containerStats() if online else {"collected_at": None, "containers": []}
        return ok(
            {
                "host": hostResources(),
                "containers": stats["containers"],
                "collected_at": stats["collected_at"],
                "agent_online": online,
            },
            request=request,
        )


class MonitorQueueView(ConsoleAdminView):
    def get(self, request):
        try:
            return ok(queueOverview(), request=request)
        except Exception as exc:
            return _queueUnavailable(request, exc)


class MonitorFailedJobListView(ConsoleAdminView):
    def get(self, request):
        queue_name = request.query_params.get("queue") or "pdf"
        if queue_name not in settings.RQ_QUEUES:
            return fail("CONSOLE_QUEUE_INVALID", "未知队列", request=request, status=400)
        try:
            return ok({"items": failedJobs(queue_name)}, request=request)
        except Exception as exc:
            return _queueUnavailable(request, exc)


class MonitorFailedJobRequeueView(ConsoleAdminView):
    def post(self, request, queue_name, job_id):
        from rq.exceptions import InvalidJobOperation, NoSuchJobError

        if queue_name not in settings.RQ_QUEUES:
            return fail("CONSOLE_QUEUE_INVALID", "未知队列", request=request, status=400)
        try:
            requeueFailedJob(queue_name, job_id)
        except (InvalidJobOperation, NoSuchJobError):
            return fail("CONSOLE_JOB_NOT_FOUND", "任务不在失败列表中", request=request, status=404)
        except Exception as exc:
            return _queueUnavailable(request, exc)
        return ok({"id": job_id}, message="已重新入队", request=request)


class MonitorDocumentFailureListView(ConsoleAdminView):
    def get(self, request):
        return ok({"items": documentFailures()}, request=request)


class MonitorDocumentRetryView(ConsoleAdminView):
    def post(self, request, kind, object_id):
        try:
            data = retryDocumentGeneration(kind, object_id, request.user.id)
        except DocumentRetryError as exc:
            return fail(exc.code, exc.message, request=request, status=exc.status)
        return ok(data, message="已加入生成队列", request=request)
