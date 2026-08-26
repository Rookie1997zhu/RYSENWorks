from django.db.models.deletion import ProtectedError
from rest_framework import viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated

from apps.catalog.models import Customer, Product
from apps.catalog.serializers import CustomerSerializer, ProductSerializer
from apps.common.pagination import StandardPagination
from apps.common.permissions import IsAdminRole
from apps.common.response import fail, ok


def _agent_debug_log(hypothesis_id, location, message, data=None):
    # #region agent log
    import json
    import time
    import urllib.request
    from pathlib import Path

    payload = {
        "sessionId": "f45366",
        "runId": "pre-fix",
        "hypothesisId": hypothesis_id,
        "location": location,
        "message": message,
        "data": data or {},
        "timestamp": int(time.time() * 1000),
    }
    line = json.dumps(payload, ensure_ascii=False) + "\n"
    for path in (
        Path("/app/debug-f45366.log"),
        Path(r"C:\Users\ROG STRIX\Desktop\ERP\easy ERP\debug-f45366.log"),
    ):
        try:
            path.open("a", encoding="utf-8").write(line)
        except Exception:
            pass
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    for url in (
        "http://host.docker.internal:7461/ingest/a13b8ccf-aae6-47c1-b672-4893a9423b3d",
        "http://127.0.0.1:7461/ingest/a13b8ccf-aae6-47c1-b672-4893a9423b3d",
    ):
        try:
            req = urllib.request.Request(
                url,
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "X-Debug-Session-Id": "f45366",
                },
                method="POST",
            )
            urllib.request.urlopen(req, timeout=1)
            break
        except Exception:
            continue
    # #endregion


class CustomerViewSet(viewsets.ModelViewSet):
    queryset = Customer.objects.all()
    serializer_class = CustomerSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = StandardPagination

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsAuthenticated(), IsAdminRole()]
        return super().get_permissions()

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = self.get_serializer(queryset, many=True)
        return ok(serializer.data, request=request)

    def retrieve(self, request, *args, **kwargs):
        return ok(self.get_serializer(self.get_object()).data, request=request)

    def create(self, request, *args, **kwargs):
        # #region agent log
        _agent_debug_log(
            "B",
            "catalog/views.py:create",
            "customer create entry",
            {
                "user": getattr(request.user, "username", None),
                "role": getattr(request.user, "role", None),
                "host": request.get_host(),
                "keys": sorted(list(request.data.keys())) if hasattr(request.data, "keys") else [],
                "name_len": len(str(request.data.get("name") or "")),
            },
        )
        # #endregion
        serializer = self.get_serializer(data=request.data)
        if not serializer.is_valid():
            # #region agent log
            _agent_debug_log(
                "A",
                "catalog/views.py:create",
                "customer create validation failed",
                {"errors": serializer.errors},
            )
            # #endregion
            raise ValidationError(serializer.errors)
        serializer.save()
        # #region agent log
        _agent_debug_log(
            "A",
            "catalog/views.py:create",
            "customer create success",
            {"id": serializer.data.get("id")},
        )
        # #endregion
        return ok(serializer.data, message="创建成功", request=request, status=201)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return ok(serializer.data, message="更新成功", request=request)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        try:
            instance.delete()
        except ProtectedError:
            return fail(
                "CUSTOMER_HAS_ORDERS",
                "该客户仍有关联订单，无法删除",
                request=request,
                status=409,
            )
        return ok({}, message="删除成功", request=request)


class ProductViewSet(viewsets.ModelViewSet):
    queryset = Product.objects.all()
    serializer_class = ProductSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = StandardPagination

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsAuthenticated(), IsAdminRole()]
        return super().get_permissions()

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = self.get_serializer(queryset, many=True)
        return ok(serializer.data, request=request)

    def retrieve(self, request, *args, **kwargs):
        return ok(self.get_serializer(self.get_object()).data, request=request)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return ok(serializer.data, message="创建成功", request=request, status=201)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return ok(serializer.data, message="更新成功", request=request)

    def destroy(self, request, *args, **kwargs):
        self.get_object().delete()
        return ok({}, message="删除成功", request=request)
