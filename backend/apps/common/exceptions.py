import logging

from rest_framework.views import exception_handler

from apps.common.response import fail

logger = logging.getLogger(__name__)


def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)
    request = context.get("request")
    if response is None:
        view = context.get("view")
        logger.error(
            "unhandled api exception view=%s path=%s",
            type(view).__name__ if view else "",
            getattr(request, "path", ""),
            exc_info=exc,
        )
        django_request = getattr(request, "_request", None)
        if django_request is not None:
            django_request.server_error_summary = f"{type(exc).__name__}: {exc}"[:300]
        return fail(
            "INTERNAL_ERROR",
            "服务器内部错误",
            request=request,
            status=500,
        )

    errors = response.data
    message = "请求失败"
    if isinstance(errors, dict):
        if "detail" in errors:
            message = str(errors.get("detail"))
            errors = {"detail": errors.get("detail")}
        else:
            message = "校验失败"
    elif isinstance(errors, list) and errors:
        message = str(errors[0])

    code = "VALIDATION_ERROR"
    if response.status_code == 401:
        code = "AUTH_UNAUTHORIZED"
    elif response.status_code == 403:
        code = "AUTH_FORBIDDEN"
    elif response.status_code == 404:
        code = "NOT_FOUND"
    elif response.status_code == 409:
        code = "CONFLICT"
    elif response.status_code == 429:
        path = getattr(request, "path", "") or ""
        code = "RELEASE_RATE_LIMITED" if "/console/releases" in path else "RATE_LIMITED"
        message = "发布过于频繁，请稍后再试" if code == "RELEASE_RATE_LIMITED" else "请求过于频繁，请稍后再试"

    response.data = {
        "code": code,
        "message": message,
        "errors": errors,
        "request_id": getattr(request, "request_id", "") if request else "",
    }
    return response
