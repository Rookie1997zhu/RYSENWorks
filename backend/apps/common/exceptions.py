from rest_framework.views import exception_handler

from apps.common.response import fail


def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)
    request = context.get("request")
    if response is None:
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

    response.data = {
        "code": code,
        "message": message,
        "errors": errors,
        "request_id": getattr(request, "request_id", "") if request else "",
    }
    return response
