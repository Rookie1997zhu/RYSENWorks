from decimal import Decimal

from django.conf import settings
from django.db.models import Count, Exists, F, Max, Min, OuterRef, Q, Subquery
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.common.gemini_translate import (
    GeminiNotConfiguredError,
    GeminiRateLimitError,
    GeminiTranslateError,
    translate_fields,
)
from apps.common.pagination import StandardPagination
from apps.common.permissions import IsNotCustomerRole, RequirePermission, userHasPermission
from apps.common.response import fail, ok
from apps.material_arrivals.models import ArrivalImport, ArrivalManualComplete, ArrivalRow
from apps.material_arrivals.parser import ArrivalImportError, arrival_status
from apps.material_arrivals.services import (
    ArrivalManualCompleteError,
    arrivalOrderNorm,
    arrivalStatusForOrderNo,
    build_preview,
    commit_preview,
    confirm_manual_complete,
    localDayStart,
    mark_seen,
    normalizeOrderNo,
    rowIsChanged,
    systemOrderNorm,
    unread_count,
)
from apps.orders.models import Order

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


def linkedOrderIdQuery():
    return (
        Order.objects.annotate(_norm=systemOrderNorm())
        .filter(_norm=OuterRef("norm_no"))
        .values("id")[:1]
    )


def groupArrivalOrders(base, *, highlight_after=None):
    """按原始客户订单编号汇总。关联用标准化订单号，完成情况按该组全部行计算。"""
    annotations = {
        "total": Count("id"),
        "complete": Count("id", filter=Q(status=ArrivalRow.Status.COMPLETE)),
        "partial": Count("id", filter=Q(status=ArrivalRow.Status.PARTIAL)),
        "pending": Count("id", filter=Q(status=ArrivalRow.Status.PENDING)),
        "latest_plan_date": Max("plan_date"),
        "order_id": Subquery(linkedOrderIdQuery()),
    }
    if highlight_after is not None:
        today_start = localDayStart()
        annotations["changed"] = Count(
            "id",
            filter=Q(changed_import_id__gt=highlight_after) | Q(manual_changed_at__gte=today_start),
        )
    return (
        base.annotate(norm_no=arrivalOrderNorm())
        .values("customer_order_no", "norm_no")
        .annotate(**annotations)
    )


def filterOrderBucket(grouped, bucket):
    """三类互斥。已完成含已关联且全部到齐，以及未关联但已人工确认且仍然全部到齐。空订单号不进入任何一类。"""
    confirmed = ArrivalManualComplete.objects.values("norm_no")
    ready = Q(partial=0, pending=0)
    if bucket == "complete":
        linked = Q(order_id__isnull=False) & ready
        reviewed = Q(order_id__isnull=True, norm_no__in=confirmed) & ready
        return grouped.filter(linked | reviewed).exclude(norm_no="")
    if bucket == "open":
        return grouped.filter(order_id__isnull=False).filter(Q(partial__gt=0) | Q(pending__gt=0))
    if bucket == "unlinked":
        reviewed = Q(norm_no__in=confirmed) & ready
        return grouped.filter(order_id__isnull=True).exclude(norm_no="").exclude(reviewed)
    return grouped


def filterOrderStatus(grouped, status):
    if status == "open":
        return grouped.filter(Q(partial__gt=0) | Q(pending__gt=0))
    if status == "complete":
        return grouped.filter(partial=0, pending=0)
    if status == "partial":
        return grouped.filter(partial__gt=0)
    if status == "pending":
        return grouped.filter(pending__gt=0)
    return grouped


def summarizeArrivalRows(qs):
    counts = qs.aggregate(
        total=Count("id"),
        complete=Count("id", filter=Q(status=ArrivalRow.Status.COMPLETE)),
        partial=Count("id", filter=Q(status=ArrivalRow.Status.PARTIAL)),
        pending=Count("id", filter=Q(status=ArrivalRow.Status.PENDING)),
    )
    return {
        "total": counts["total"],
        "shortage": counts["partial"] + counts["pending"],
        "complete": counts["complete"],
        "pending": counts["pending"],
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


class ArrivalManualCompleteSerializer(serializers.Serializer):
    customer_order_no = serializers.CharField(allow_blank=False, trim_whitespace=True)


class ArrivalQuerySerializer(serializers.Serializer):
    search = serializers.CharField(required=False, allow_blank=True, default="")
    status = serializers.ChoiceField(
        required=False,
        allow_blank=True,
        choices=["", "complete", "partial", "pending", "open"],
        default="",
    )
    bucket = serializers.ChoiceField(
        required=False,
        allow_blank=True,
        choices=["", "complete", "open", "unlinked"],
        default="",
    )
    ordering = serializers.CharField(required=False, allow_blank=True, default="")
    changed = serializers.CharField(required=False, allow_blank=True, default="")
    changed_after = serializers.IntegerField(required=False, min_value=0)
    order_no = serializers.CharField(required=False, allow_blank=True)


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
            "change_kind",
            "previous_values",
        )
        read_only_fields = fields

    def get_is_changed(self, obj):
        seen_id = self.context.get("seen_import_id") or 0
        today_start = self.context.get("today_start")
        return rowIsChanged(obj, seen_import_id=seen_id, today_start=today_start)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        show_prices = self.context.get("show_prices")
        if not data.get("is_changed"):
            data["change_kind"] = ""
            data["previous_values"] = {}
        elif not show_prices:
            previous = dict(data.get("previous_values") or {})
            previous.pop("total_price", None)
            data["previous_values"] = previous
        if not show_prices:
            for field in PRICE_FIELDS:
                data.pop(field, None)
        return data


class ArrivalDeliveredDeltaSerializer(serializers.Serializer):
    """delta 为非 0 整数；正数增加交货，负数减少交货。"""

    delta = serializers.IntegerField(required=True)

    def validate_delta(self, value):
        if value == 0:
            raise serializers.ValidationError("增减量不能为 0")
        return value


class ArrivalRowDetailView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole, RequirePermission]
    permission_code = "arrival.adjust"

    def patch(self, request, pk):
        row = get_object_or_404(ArrivalRow, pk=pk)
        serializer = ArrivalDeliveredDeltaSerializer(data=request.data)
        if not serializer.is_valid():
            return fail("VALIDATION_ERROR", "校验失败", errors=serializer.errors, request=request)
        delta = Decimal(serializer.validated_data["delta"])
        current = row.delivered_qty if row.delivered_qty is not None else Decimal("0")
        delivered = (current + delta).quantize(Decimal("0.0001"))
        if delivered < 0:
            return fail(
                "VALIDATION_ERROR",
                "交货数量不能减为负数",
                errors={"delta": ["交货数量不能减为负数"]},
                request=request,
            )
        previous = dict(row.previous_values or {})
        previous["delivered_qty"] = str(row.delivered_qty) if row.delivered_qty is not None else None
        row.previous_values = previous
        row.change_kind = "updated"
        row.manual_changed_at = timezone.now()
        row.delivered_qty = delivered
        row.status = arrival_status(row.order_qty, delivered)
        if row.order_qty is not None:
            row.delay_qty = (delivered - row.order_qty).quantize(Decimal("0.0001"))
        else:
            row.delay_qty = None
        row.save(
            update_fields=[
                "delivered_qty",
                "status",
                "delay_qty",
                "previous_values",
                "change_kind",
                "manual_changed_at",
            ]
        )
        show_prices = userHasPermission(request.user, "arrival.import")
        data = ArrivalRowSerializer(
            row,
            context={
                "request": request,
                "show_prices": show_prices,
                "seen_import_id": _seen_import_id(request.user),
                "today_start": localDayStart(),
            },
        ).data
        return ok(data, message="已更新", request=request)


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
        from apps.orders.services import excludeSampleArrivalRows

        qs = excludeSampleArrivalRows(ArrivalRow.objects.all(), request.user)
        # 页头统计：在任何筛选之前计算
        summary = summarizeArrivalRows(qs)
        search = params["search"].strip()
        if search:
            qs = qs.filter(
                Q(customer_order_no__icontains=search)
                | Q(po_no__icontains=search)
                | Q(part_name__icontains=search)
                | Q(specification__icontains=search)
                | Q(supplier__icontains=search)
            )
        if "order_no" in params:
            qs = qs.annotate(_order_norm=arrivalOrderNorm()).filter(
                _order_norm=normalizeOrderNo(params["order_no"])
            )
        bucket = params.get("bucket") or ""
        if bucket:
            bucket_base = excludeSampleArrivalRows(ArrivalRow.objects.all(), request.user)
            grouped = filterOrderBucket(groupArrivalOrders(bucket_base), bucket)
            qs = qs.filter(customer_order_no__in=grouped.values("customer_order_no"))
        else:
            status = params["status"]
            if status == "open":
                qs = qs.filter(status__in=[ArrivalRow.Status.PARTIAL, ArrivalRow.Status.PENDING])
            elif status:
                qs = qs.filter(status=status)
        seen_id = _seen_import_id(request.user)
        highlight_after = params.get("changed_after")
        if highlight_after is None:
            highlight_after = seen_id or 0
        today_start = localDayStart()
        if params["changed"] == "1":
            qs = qs.filter(
                Q(changed_import_id__gt=highlight_after) | Q(manual_changed_at__gte=today_start)
            )
        show_prices = userHasPermission(request.user, "arrival.import")
        qs = applyArrivalOrdering(qs, params["ordering"], allow_prices=show_prices)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        serializer = ArrivalRowSerializer(
            page,
            many=True,
            context={
                "request": request,
                "show_prices": show_prices,
                "seen_import_id": highlight_after,
                "today_start": today_start,
            },
        )
        response = paginator.get_paginated_response(serializer.data)
        response.data["data"]["summary"] = summary
        if "order_no" in params:
            response.data["data"]["status"] = arrivalStatusForOrderNo(params["order_no"])
        return response


class ArrivalOrderSummaryView(APIView):
    """按客户订单编号汇总。搜索先命中行，再汇总这些订单的全部行。"""

    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def get(self, request):
        query = ArrivalQuerySerializer(data=request.query_params)
        if not query.is_valid():
            return fail("VALIDATION_ERROR", "查询参数不正确", errors=query.errors, request=request)
        params = query.validated_data
        from apps.orders.services import excludeSampleArrivalRows

        base = excludeSampleArrivalRows(ArrivalRow.objects.all(), request.user)
        search = params["search"].strip()
        if search:
            matched = base.filter(
                Q(customer_order_no__icontains=search)
                | Q(po_no__icontains=search)
                | Q(part_name__icontains=search)
                | Q(specification__icontains=search)
                | Q(supplier__icontains=search)
            ).values_list("customer_order_no", flat=True)
            base = excludeSampleArrivalRows(
                ArrivalRow.objects.filter(customer_order_no__in=matched),
                request.user,
            )
        seen_id = _seen_import_id(request.user)
        highlight_after = params.get("changed_after")
        if highlight_after is None:
            highlight_after = seen_id or 0
        grouped = groupArrivalOrders(base, highlight_after=highlight_after)
        bucket = params.get("bucket") or ""
        if bucket:
            grouped = filterOrderBucket(grouped, bucket)
        else:
            grouped = filterOrderStatus(grouped, params["status"])
        if params.get("changed") == "1":
            grouped = grouped.filter(changed__gt=0)
        ordering = (params["ordering"] or "").strip()
        if ordering in ("customer_order_no", "-customer_order_no"):
            grouped = grouped.order_by(ordering)
        elif ordering in ("latest_plan_date", "-latest_plan_date"):
            grouped = grouped.order_by(ordering, "customer_order_no")
        else:
            grouped = grouped.annotate(open_count=F("partial") + F("pending")).order_by(
                "-open_count", "customer_order_no"
            )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(grouped, request, view=self)
        items = [
            {
                "customer_order_no": row["customer_order_no"],
                "total": row["total"],
                "complete": row["complete"],
                "partial": row["partial"],
                "pending": row["pending"],
                "changed": row.get("changed", 0),
                "latest_plan_date": row["latest_plan_date"].isoformat() if row["latest_plan_date"] else None,
                "order_id": row["order_id"],
            }
            for row in page
        ]
        return paginator.get_paginated_response(items)


class ArrivalOrderStatusView(APIView):
    """按传入的系统订单号返回来料到齐情况。来料表里没有的订单号不返回。"""

    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def get(self, request):
        raw = request.query_params.get("order_nos")
        if raw is None:
            return fail("VALIDATION_ERROR", "查询参数不正确", errors={"order_nos": "必填"}, request=request)
        originals = [part.strip() for part in str(raw).split(",") if part.strip()]
        if len(originals) > 100:
            return fail(
                "VALIDATION_ERROR",
                "一次最多查询 100 个订单号",
                errors={"order_nos": "最多 100 个"},
                request=request,
            )
        norms = {normalizeOrderNo(item) for item in originals}
        grouped = (
            ArrivalRow.objects.annotate(norm_no=arrivalOrderNorm())
            .filter(norm_no__in=norms)
            .values("norm_no")
            .annotate(
                total=Count("id"),
                complete=Count("id", filter=Q(status=ArrivalRow.Status.COMPLETE)),
                partial=Count("id", filter=Q(status=ArrivalRow.Status.PARTIAL)),
                pending=Count("id", filter=Q(status=ArrivalRow.Status.PENDING)),
            )
        )
        by_norm = {row["norm_no"]: row for row in grouped}
        items = {}
        for original in originals:
            row = by_norm.get(normalizeOrderNo(original))
            if not row:
                continue
            items[original] = {
                "total": row["total"],
                "complete": row["complete"],
                "partial": row["partial"],
                "pending": row["pending"],
            }
        return ok({"items": items}, request=request)


class ArrivalUnmatchedView(APIView):
    """来料表里有、系统订单里找不到的订单号。空订单号不列出。"""

    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def get(self, request):
        linked = Order.objects.annotate(_norm=systemOrderNorm()).filter(_norm=OuterRef("norm_no"))
        grouped = (
            ArrivalRow.objects.annotate(norm_no=arrivalOrderNorm())
            .exclude(norm_no="")
            .annotate(_linked=Exists(linked))
            .filter(_linked=False)
            .values("norm_no")
            .annotate(row_count=Count("id"), customer_order_no=Min("customer_order_no"))
            .order_by("customer_order_no")
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(grouped, request, view=self)
        items = [
            {"customer_order_no": row["customer_order_no"], "row_count": row["row_count"]}
            for row in page
        ]
        return paginator.get_paginated_response(items)


class ArrivalManualCompleteView(APIView):
    """把未关联且全部到齐的订单确认进已完成。重复确认返回成功。"""

    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def post(self, request):
        serializer = ArrivalManualCompleteSerializer(data=request.data)
        if not serializer.is_valid():
            return fail("VALIDATION_ERROR", "请填写订单号", errors=serializer.errors, request=request)
        try:
            norm_no = confirm_manual_complete(serializer.validated_data["customer_order_no"], request.user)
        except ArrivalManualCompleteError as exc:
            return fail(exc.code, exc.message, errors=exc.errors, request=request)
        return ok(
            {
                "customer_order_no": serializer.validated_data["customer_order_no"],
                "norm_no": norm_no,
            },
            request=request,
        )


class ArrivalRemovedView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def get(self, request):
        raw = request.query_params.get("changed_after")
        if raw is None or raw == "":
            highlight_after = _seen_import_id(request.user) or 0
        else:
            try:
                highlight_after = int(raw)
            except (TypeError, ValueError):
                return fail("VALIDATION_ERROR", "查询参数不正确", errors={"changed_after": "整数"}, request=request)
            if highlight_after < 0:
                return fail("VALIDATION_ERROR", "查询参数不正确", errors={"changed_after": "不能小于 0"}, request=request)
        records = ArrivalImport.objects.filter(id__gt=highlight_after, removed_count__gt=0).order_by("-id")
        items = [
            {
                "import_id": record.pk,
                "created_at": record.created_at,
                "removed_count": record.removed_count,
                "removed_truncated": record.removed_truncated,
                "rows": record.removed_rows or [],
            }
            for record in records
        ]
        return ok({"items": items}, request=request)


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


ARRIVAL_TRANSLATION_FIELDS = ("part_name", "specification", "supplier")
ARRIVAL_TRANSLATION_FIELD_LIMIT = 300


class ArrivalTranslationSerializer(serializers.Serializer):
    target_lang = serializers.ChoiceField(choices=["zh-CN", "ko-KR"])
    fields = serializers.DictField(child=serializers.CharField(allow_blank=True), allow_empty=True)

    def validate_fields(self, value):
        if len(value) > ARRIVAL_TRANSLATION_FIELD_LIMIT:
            raise serializers.ValidationError(f"一次最多翻译 {ARRIVAL_TRANSLATION_FIELD_LIMIT} 个字段")
        cleaned = {}
        for key, text in value.items():
            field_name = key.split(":", 1)[-1]
            if field_name not in ARRIVAL_TRANSLATION_FIELDS:
                raise serializers.ValidationError("只能翻译物料名称、规格型号和供应商")
            stripped = (text or "").strip()
            if stripped:
                cleaned[key] = stripped
        return cleaned


def splitTranslationFields(fields, max_chars):
    """按字符上限拆批，避免一次超过 Gemini 字段翻译上限。"""
    batches = []
    current = {}
    size = 0
    for key, value in fields.items():
        if current and size + len(value) > max_chars:
            batches.append(current)
            current = {}
            size = 0
        current[key] = value
        size += len(value)
    if current:
        batches.append(current)
    return batches


class ArrivalTranslationView(APIView):
    """把来料行的物料名、规格、供应商译成界面语言。不落库。"""

    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def post(self, request):
        serializer = ArrivalTranslationSerializer(data=request.data)
        if not serializer.is_valid():
            return fail("VALIDATION_ERROR", "校验失败", errors=serializer.errors, request=request)
        fields = serializer.validated_data["fields"]
        if not fields:
            return ok({"fields": {}}, request=request)
        target_lang = serializer.validated_data["target_lang"]
        max_chars = getattr(settings, "GEMINI_TRANSLATE_MAX_CHARS", 8000)
        translated = {}
        try:
            for batch in splitTranslationFields(fields, max_chars):
                translated.update(translate_fields(batch, target_lang, user_id=request.user.id))
        except GeminiNotConfiguredError:
            return fail("GEMINI_NOT_CONFIGURED", "翻译服务未配置", request=request, status=503)
        except GeminiRateLimitError:
            return fail("GEMINI_RATE_LIMITED", "翻译请求过于频繁，请稍后再试", request=request, status=429)
        except GeminiTranslateError:
            return fail("GEMINI_TRANSLATE_FAILED", "翻译失败，请稍后重试", request=request, status=502)
        return ok({"fields": translated}, message="翻译成功", request=request)
