from rest_framework.response import Response


def ok(data=None, message="成功", request=None, status=200):
    request_id = ""
    if request is not None:
        request_id = getattr(request, "request_id", "") or ""
    return Response(
        {"code": "OK", "message": message, "data": data if data is not None else {}, "request_id": request_id},
        status=status,
    )


def fail(code, message, errors=None, request=None, status=400):
    request_id = ""
    if request is not None:
        request_id = getattr(request, "request_id", "") or ""
    body = {"code": code, "message": message, "request_id": request_id}
    if errors is not None:
        body["errors"] = errors
    return Response(body, status=status)
