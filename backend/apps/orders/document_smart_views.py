"""Order-scoped smart import API for Ordersheet, PI, and shipment."""
from rest_framework import serializers
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.boms.import_parser import MAX_IMPORT_BYTES
from apps.common.permission_registry import userHasPermission
from apps.common.response import fail, ok
from apps.orders.access import getOrderForUser
from apps.orders.document_smart_extract import DocumentSmartError
from apps.orders.document_smart_service import (
    cancelDocumentSmartImport,
    confirmDocumentSmartImport,
    createDocumentSmartImport,
    permissionForTarget,
    publicPreview,
    retryDocumentSmartImport,
    updateDocumentSmartImportPreview,
)
from apps.orders.models import DocumentSmartImport


class DocumentSmartImportSerializer(serializers.ModelSerializer):
    preview = serializers.SerializerMethodField()

    class Meta:
        model = DocumentSmartImport
        fields = (
            "id",
            "order",
            "target_kind",
            "original_name",
            "file_sha256",
            "source_kind",
            "status",
            "error",
            "preview",
            "warnings",
            "ai_calls",
            "result_ordersheet",
            "result_proforma",
            "result_shipment",
            "pair_status",
            "pair_ordersheet",
            "pair_proforma",
            "created_at",
            "updated_at",
            "extracted_at",
            "confirmed_at",
        )
        read_only_fields = fields

    def get_preview(self, obj):
        return publicPreview(obj.preview)


def _job(order, import_id: int):
    return DocumentSmartImport.objects.filter(order=order, pk=import_id).first()


def _guard(request, kind: str):
    try:
        code = permissionForTarget(kind)
    except DocumentSmartError as exc:
        return fail(exc.code, exc.message, request=request, status=400)
    if not userHasPermission(request.user, code):
        return fail("FORBIDDEN", "无权限", request=request, status=403)
    return None


class DocumentSmartImportListCreateView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request, order_id):
        order = getOrderForUser(request.user, order_id)
        kind = (request.query_params.get("target_kind") or "").strip()
        denied = _guard(request, kind)
        if denied:
            return denied
        qs = DocumentSmartImport.objects.filter(order=order, target_kind=kind).order_by("-id")[:50]
        return ok(DocumentSmartImportSerializer(qs, many=True).data, request=request)

    def post(self, request, order_id):
        order = getOrderForUser(request.user, order_id)
        kind = (request.data.get("target_kind") or "").strip()
        denied = _guard(request, kind)
        if denied:
            return denied
        uploaded = request.FILES.get("file")
        if not uploaded:
            return fail("VALIDATION_ERROR", "请上传 .xlsx 或 .pdf 文件", errors={"file": ["必填"]}, request=request, status=400)
        size = getattr(uploaded, "size", None)
        if size is not None and size > MAX_IMPORT_BYTES:
            return fail("DOC_SMART_TOO_LARGE", f"文件过大，上限 {MAX_IMPORT_BYTES // (1024 * 1024)}MB", request=request, status=400)
        try:
            job = createDocumentSmartImport(order=order, uploaded=uploaded, actor=request.user, target_kind=kind)
        except DocumentSmartError as exc:
            return fail(exc.code, exc.message, request=request, status=400)
        return ok(DocumentSmartImportSerializer(job).data, message="已上传，正在识别", request=request, status=201)


class DocumentSmartImportDetailView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get(self, request, order_id, import_id):
        order = getOrderForUser(request.user, order_id)
        job = _job(order, import_id)
        if job is None:
            return fail("NOT_FOUND", "导入任务不存在", request=request, status=404)
        denied = _guard(request, job.target_kind)
        if denied:
            return denied
        return ok(DocumentSmartImportSerializer(job).data, request=request)

    def patch(self, request, order_id, import_id):
        order = getOrderForUser(request.user, order_id)
        job = _job(order, import_id)
        if job is None:
            return fail("NOT_FOUND", "导入任务不存在", request=request, status=404)
        denied = _guard(request, job.target_kind)
        if denied:
            return denied
        preview = request.data.get("preview")
        if not isinstance(preview, dict):
            return fail("VALIDATION_ERROR", "preview 必须为对象", request=request, status=400)
        try:
            job = updateDocumentSmartImportPreview(job=job, preview=preview)
        except DocumentSmartError as exc:
            return fail(exc.code, exc.message, request=request, status=400)
        return ok(DocumentSmartImportSerializer(job).data, message="预览已更新", request=request)


class DocumentSmartImportConfirmView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, order_id, import_id):
        order = getOrderForUser(request.user, order_id)
        job = _job(order, import_id)
        if job is None:
            return fail("NOT_FOUND", "导入任务不存在", request=request, status=404)
        denied = _guard(request, job.target_kind)
        if denied:
            return denied
        existed = job.status == DocumentSmartImport.Status.CONFIRMED
        overwrite = bool(request.data.get("overwrite"))
        try:
            job = confirmDocumentSmartImport(
                job=job, actor=request.user, overwrite=overwrite
            )
        except DocumentSmartError as exc:
            status = 409 if exc.code == "DOC_SMART_OVERWRITE_REQUIRED" else 400
            return fail(
                exc.code,
                exc.message,
                errors=getattr(exc, "errors", None),
                request=request,
                status=status,
            )
        return ok(
            DocumentSmartImportSerializer(job).data,
            message="已确认",
            request=request,
            status=200 if existed else 201,
        )


class DocumentSmartImportCancelView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, order_id, import_id):
        order = getOrderForUser(request.user, order_id)
        job = _job(order, import_id)
        if job is None:
            return fail("NOT_FOUND", "导入任务不存在", request=request, status=404)
        denied = _guard(request, job.target_kind)
        if denied:
            return denied
        try:
            job = cancelDocumentSmartImport(job=job)
        except DocumentSmartError as exc:
            return fail(exc.code, exc.message, request=request, status=400)
        return ok(DocumentSmartImportSerializer(job).data, message="已取消", request=request)


class DocumentSmartImportRetryView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, order_id, import_id):
        order = getOrderForUser(request.user, order_id)
        job = _job(order, import_id)
        if job is None:
            return fail("NOT_FOUND", "导入任务不存在", request=request, status=404)
        denied = _guard(request, job.target_kind)
        if denied:
            return denied
        try:
            job = retryDocumentSmartImport(job=job)
        except DocumentSmartError as exc:
            return fail(exc.code, exc.message, request=request, status=400)
        return ok(DocumentSmartImportSerializer(job).data, message="已重新排队识别", request=request)
