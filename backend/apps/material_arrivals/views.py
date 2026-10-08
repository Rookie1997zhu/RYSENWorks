from django.db.models import Q
from rest_framework import serializers
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.common.pagination import StandardPagination
from apps.common.permissions import IsNotCustomerRole, RequirePermission, userHasPermission
from apps.common.response import fail, ok
from apps.material_arrivals.models import ArrivalImport, ArrivalRow
from apps.material_arrivals.parser import ArrivalImportError
from apps.material_arrivals.services import build_preview, commit_preview, mark_seen, unread_count

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
PRICE_FIELDS = ("unit_price", "total_price")
ARRIVAL_ORDERING_FIELDS = {
    "customer_order_no",
    "po_no",
    "order_date",
    "part_name",
    "specification",
    "unit_price",
    "total_price",
    "order_qty",
    "delivered_qty",
    "delay_qty",
    "plan_date",
    "supplier",
    "status",
    "row_no",
}


def applyArrivalOrdering(queryset, ordering_param: str, *, allow_prices: bool):
    """白名单排序。非法字段、以及无权看价时的价格列，都回到表格行号。"""
    raw = (ordering_param or "").strip()
    descending = raw.startswith("-")
    key = raw[1:] if descending else raw
    if key not in ARRIVAL_ORDERING_FIELDS or (key in PRICE_FIELDS and not allow_prices):
        return queryset.order_by("row_no", "id")
    order_expr = f"-{key}" if descending else key
    return queryset.order_by(order_expr, "id")


def _import_error(exc: ArrivalImportError, request):
    status = 409 if exc.code == "ARRIVAL_IMPORT_STALE" else 400
    return fail(exc.code, exc.message, errors=exc.errors, request=request, status=status)


class ArrivalQuerySerializer(serializers.Serializer):
    search = serializers.CharField(required=False, allow_blank=True, default="")
    status = serializers.ChoiceField(
        required=False,
        allow_blank=True,
        choices=["", "complete", "partial", "pending", "open"],
        default="",
    )
    ordering = serializers.CharField(required=False, allow_blank=True, default="")
    changed = serializers.CharField(required=False, allow_blank=True, default="")
    changed_after = serializers.IntegerField(required=False, min_value=0)


class ArrivalRowSerializer(serializers.ModelSerializer):
    is_changed = serializers.SerializerMethodField()

    class Meta:
        model = ArrivalRow
        fields = (
            "id",
            "row_no",
            "customer_order_no",
            "po_no",
            "order_date",
            "part_name",
            "specification",
            "unit_price",
            "total_price",
            "order_qty",
            "delivered_qty",
            "delay_qty",
            "plan_date",
            "supplier",
            "status",
            "is_changed",
        )
        read_only_fields = fields

    def get_is_changed(self, obj):
        seen_id = self.context.get("seen_import_id") or 0
        return bool(obj.changed_import_id and obj.changed_import_id > seen_id)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if not self.context.get("show_prices"):
            for field in PRICE_FIELDS:
                data.pop(field, None)
        return data


class ArrivalImportSerializer(serializers.ModelSerializer):
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = ArrivalImport
        fields = (
            "id",
            "file_name",
            "sheet_name",
            "row_count",
            "added_count",
            "updated_count",
            "removed_count",
            "changed_count",
            "actor_name",
            "created_at",
        )
        read_only_fields = fields

    def get_actor_name(self, obj):
        user = obj.actor
        if not user:
            return ""
        return (user.first_name or "").strip() or user.username


def _seen_import_id(user):
    state = getattr(user, "arrival_read_state", None)
    if state is None:
        from apps.material_arrivals.models import ArrivalReadState

        state = ArrivalReadState.objects.filter(user=user).first()
    return state.last_seen_import_id if state else 0


class ArrivalListView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def get(self, request):
        query = ArrivalQuerySerializer(data=request.query_params)
        if not query.is_valid():
            return fail("VALIDATION_ERROR", "查询参数不正确", errors=query.errors, request=request)
        params = query.validated_data
        qs = ArrivalRow.objects.all()
        search = params["search"].strip()
        if search:
            qs = qs.filter(
                Q(customer_order_no__icontains=search)
                | Q(po_no__icontains=search)
                | Q(part_name__icontains=search)
                | Q(specification__icontains=search)
                | Q(supplier__icontains=search)
            )
        status = params["status"]
        if status == "open":
            qs = qs.filter(status__in=[ArrivalRow.Status.PARTIAL, ArrivalRow.Status.PENDING])
        elif status:
            qs = qs.filter(status=status)
        seen_id = _seen_import_id(request.user)
        highlight_after = params.get("changed_after")
        if highlight_after is None:
            highlight_after = seen_id or 0
        if params["changed"] == "1":
            qs = qs.filter(changed_import_id__gt=highlight_after)
        show_prices = userHasPermission(request.user, "arrival.import")
        qs = applyArrivalOrdering(qs, params["ordering"], allow_prices=show_prices)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        serializer = ArrivalRowSerializer(
            page,
            many=True,
            context={"request": request, "show_prices": show_prices, "seen_import_id": highlight_after},
        )
        return paginator.get_paginated_response(serializer.data)


class ArrivalPreviewView(APIView):
    permission_classes = [IsAuthenticated, RequirePermission]
    permission_code = "arrival.import"
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        upload = request.FILES.get("file")
        if upload is None:
            return fail("ARRIVAL_IMPORT_FILE_INVALID", "请上传 Excel 文件", errors={"file": "必填"}, request=request)
        name = upload.name or ""
        if not name.lower().endswith(".xlsx"):
            return fail("ARRIVAL_IMPORT_FILE_INVALID", "只支持 .xlsx 文件", request=request)
        if upload.size > MAX_UPLOAD_BYTES:
            return fail("ARRIVAL_IMPORT_FILE_INVALID", "文件不能超过 10 MB", request=request)
        content = upload.read()
        try:
            data = build_preview(content, name)
        except ArrivalImportError as exc:
            return _import_error(exc, request)
        return ok(data, request=request)


class ArrivalCommitView(APIView):
    """GET 导入历史对内部员工开放；POST 确认导入需要 arrival.import。"""

    permission_code = "arrival.import"

    def get_permissions(self):
        if self.request.method == "GET":
            return [IsAuthenticated(), IsNotCustomerRole()]
        return [IsAuthenticated(), RequirePermission()]

    def get(self, request):
        rows = ArrivalImport.objects.select_related("actor").all()[:20]
        return ok(ArrivalImportSerializer(rows, many=True).data, request=request)

    def post(self, request):
        token = (request.data.get("preview_token") or "").strip()
        if not token:
            return fail(
                "VALIDATION_ERROR",
                "缺少预览令牌",
                errors={"preview_token": "必填"},
                request=request,
            )
        try:
            record = commit_preview(token, request.user, request)
        except ArrivalImportError as exc:
            return _import_error(exc, request)
        return ok(ArrivalImportSerializer(record).data, message="导入成功", request=request)


class ArrivalUnreadView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def get(self, request):
        return ok({"unread": unread_count(request.user), "seen_import_id": _seen_import_id(request.user) or 0}, request=request)


class ArrivalReadView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def post(self, request):
        mark_seen(request.user)
        return ok({"unread": 0}, request=request)
