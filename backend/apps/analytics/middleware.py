import logging
import time

from django.conf import settings

from apps.analytics.models import BehaviorEvent

logger = logging.getLogger(__name__)

EXCLUDED_PREFIXES = ("/api/analytics/", "/api/health/")


class ServerRequestMonitorMiddleware:
    """Record only slow (>= ANALYTICS_SLOW_REQUEST_MS) and 5xx API requests."""

    def __init__(self, get_response):
        self.get_response = get_response
        self.slow_ms = int(getattr(settings, "ANALYTICS_SLOW_REQUEST_MS", 1000))

    def __call__(self, request):
        path = request.path
        if not path.startswith("/api/") or path.startswith(EXCLUDED_PREFIXES):
            return self.get_response(request)

        started = time.perf_counter()
        response = self.get_response(request)
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        status_code = response.status_code
        if status_code >= 500 or elapsed_ms >= self.slow_ms:
            self._record(request, elapsed_ms, status_code)
        return response

    def _record(self, request, elapsed_ms, status_code):
        from apps.analytics.services import recordServerEvent

        event_type = (
            BehaviorEvent.EventType.SERVER_ERROR
            if status_code >= 500
            else BehaviorEvent.EventType.SERVER_SLOW
        )
        meta = {"request_id": getattr(request, "request_id", "")}
        summary = getattr(request, "server_error_summary", "")
        if summary:
            meta["error"] = summary[:300]
        try:
            recordServerEvent(
                request=request,
                event_type=event_type,
                duration_ms=elapsed_ms,
                status_code=status_code,
                meta=meta,
            )
        except Exception:
            logger.exception(
                "analytics server event record failed path=%s status=%s elapsed_ms=%s",
                request.path,
                status_code,
                elapsed_ms,
            )
