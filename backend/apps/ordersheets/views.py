from django.core.files.base import ContentFile
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.models import AuditLog
from apps.audit.services import recordAuditChanges, snapshot, snapshotRows
from apps.boms.serializers import compressUploadedImage
from apps.common.oss_storage import scheduleStorageDeletesAfterCommit
from apps.common.permissions import RequirePermission
from apps.common.response import fail, ok
from apps.orders.access import getOrderForUser
from apps.orders.models import Order, StageAttachment
from apps.orders.serializers import StageAttachmentSerializer
from apps.ordersheets.document_builder import deleteGeneratedDocuments
from apps.ordersheets.import_parser import MAX_IMPORT_BYTES, OrdersheetImportError
from apps.ordersheets.import_service import applyOrdersheetImport
from apps.ordersheets.models import Ordersheet, OrdersheetImage
from apps.ordersheets.prefill import readPrefillSource
from apps.ordersheets.serializers import OrdersheetSerializer
from apps.ordersheets.tasks import enqueue_ordersheet_document_generation


class OrderOrdersheetListCreateView(APIView):
    permission_classes = [IsAuthenticated, RequirePermission]
    permission_map = {"GET": "ordersheet.view", "POST": "ordersheet.create"}

    def get(self, request, order_id):
        order = getOrderForUser(request.user, order_id)
        qs = (
            Ordersheet.objects.filter(order=order)
            .prefetch_related("items", "items__image")
            .select_related("order")
        )
        data = OrdersheetSerializer(qs, many=True, context={"request": request}).data
        return ok(data, request=request)

    def post(self, request, order_id):
        order = getOrderForUser(request.user, order_id)
        ser = OrdersheetSerializer(
            data=request.data,
            context={
                "order": order,
                "request": request,
                "prefill_source": readPrefillSource(request.data, "ordersheet"),
            },
        )
        if not ser.is_valid():
            return fail(
                "VALIDATION_ERROR",
                "校验失败",
                errors=ser.errors,
                request=request,
                status=400,
            )
        ordersheet = ser.save()
        ordersheet = (
            Ordersheet.objects.filter(pk=ordersheet.pk)
            .prefetch_related("items", "items__image")
            .select_related("order")
            .first()
        )
        return ok(
            OrdersheetSerializer(ordersheet, context={"request": request}).data,
            message="已创建",
            request=request,
            status=201,
        )


ORDERSHEET_AUDIT_FIELDS = (
    "customer_display",
    "order_date",
    "export_date",
    "note",
    "status",
)
ORDERSHEET_ITEM_AUDIT_FIELDS = (
    "description",
    "model_no",
    "quantity",
    "spare_quantity",
)


def _ordersheetAuditSnapshot(ordersheet):
    values = snapshot(ordersheet, ORDERSHEET_AUDIT_FIELDS)
    values.update(
        snapshotRows(
            ordersheet.items.all(),
            "line_no",
            ORDERSHEET_ITEM_AUDIT_FIELDS,
            "items",
        )
    )
    return values


class OrdersheetDetailView(APIView):
    permission_classes = [IsAuthenticated, RequirePermission]
    permission_map = {
        "GET": "ordersheet.view",
        "PATCH": "ordersheet.edit",
        "DELETE": "ordersheet.delete",
    }

    def _getOrdersheet(self, request, ordersheet_id):
        ordersheet = get_object_or_404(
            Ordersheet.objects.prefetch_related("items", "items__image").select_related(
                "order"
            ),
            pk=ordersheet_id,
        )
        getOrderForUser(request.user, ordersheet.order_id)
        return ordersheet

    def get(self, request, ordersheet_id):
        ordersheet = self._getOrdersheet(request, ordersheet_id)
        return ok(
            OrdersheetSerializer(ordersheet, context={"request": request}).data,
            request=request,
        )

    def patch(self, request, ordersheet_id):
        ordersheet = self._getOrdersheet(request, ordersheet_id)
        before = _ordersheetAuditSnapshot(ordersheet)
        ser = OrdersheetSerializer(
            ordersheet,
            data=request.data,
            partial=True,
            context={"order": ordersheet.order, "request": request},
        )
        if not ser.is_valid():
            return fail(
                "VALIDATION_ERROR",
                "校验失败",
                errors=ser.errors,
                request=request,
                status=400,
            )
        ordersheet = ser.save()
        ordersheet = self._getOrdersheet(request, ordersheet.id)
        recordAuditChanges(
            request,
            ordersheet,
            before,
            _ordersheetAuditSnapshot(ordersheet),
            target_label=f"Ordersheet#{ordersheet.id}",
            order=ordersheet.order,
        )
        return ok(
            OrdersheetSerializer(ordersheet, context={"request": request}).data,
            message="已更新",
            request=request,
        )

    def delete(self, request, ordersheet_id):
        ordersheet = self._getOrdersheet(request, ordersheet_id)
        recordAuditChanges(
            request,
            ordersheet,
            _ordersheetAuditSnapshot(ordersheet),
            {},
            action=AuditLog.Action.DELETE,
            target_label=f"Ordersheet#{ordersheet.id}",
            order=ordersheet.order,
        )
        with transaction.atomic():
            # 先锁住单据，避免后台正在写入的文件漏删
            Ordersheet.objects.select_for_update().filter(pk=ordersheet.pk).first()
            deleteGeneratedDocuments(ordersheet)
            ordersheet.delete()
        return ok({}, message="已删除", request=request)


class OrdersheetGenerateDocumentView(APIView):
    permission_classes = [IsAuthenticated, RequirePermission]
    permission_code = "ordersheet.edit"

    def post(self, request, ordersheet_id):
        ordersheet = get_object_or_404(
            Ordersheet.objects.prefetch_related("items"), pk=ordersheet_id
        )
        getOrderForUser(request.user, ordersheet.order_id)
        if not ordersheet.items.exists():
            return fail(
                "ORDERSHEET_NO_ITEMS",
                "请先录入商品明细",
                request=request,
                status=400,
            )
        if ordersheet.generation_status in (
            Ordersheet.GenerationStatus.PENDING,
            Ordersheet.GenerationStatus.PROCESSING,
        ):
            return fail(
                "ORDERSHEET_GENERATION_BUSY",
                "Ordersheet 正在生成中",
                request=request,
                status=409,
            )
        ordersheet.generation_status = Ordersheet.GenerationStatus.PENDING
        ordersheet.generation_error = ""
        ordersheet.save(
            update_fields=["generation_status", "generation_error", "updated_at"]
        )
        enqueue_ordersheet_document_generation(ordersheet.id, request.user.id)
        return ok(
            {
                "ordersheet_id": ordersheet.id,
                "generation_status": ordersheet.generation_status,
            },
            message="已加入生成队列",
            request=request,
        )


class OrdersheetImportDocumentView(APIView):
    permission_classes = [IsAuthenticated, RequirePermission]
    permission_code = "ordersheet.edit"
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, ordersheet_id):
        ordersheet = get_object_or_404(
            Ordersheet.objects.prefetch_related("items", "items__image").select_related(
                "order"
            ),
            pk=ordersheet_id,
        )
        getOrderForUser(request.user, ordersheet.order_id)

        if ordersheet.generation_status in (
            Ordersheet.GenerationStatus.PENDING,
            Ordersheet.GenerationStatus.PROCESSING,
        ):
            return fail(
                "ORDERSHEET_GENERATION_BUSY",
                "Ordersheet 正在生成中",
                request=request,
                status=409,
            )

        uploaded = request.FILES.get("file")
        if not uploaded:
            return fail(
                "VALIDATION_ERROR",
                "请上传 Excel 文件",
                errors={"file": ["必填"]},
                request=request,
                status=400,
            )
        name = (getattr(uploaded, "name", "") or "").lower()
        if not name.endswith(".xlsx"):
            return fail(
                "ORDERSHEET_IMPORT_INVALID_TEMPLATE",
                "仅支持 .xlsx 文件",
                request=request,
                status=400,
            )
        size = getattr(uploaded, "size", 0) or 0
        if size > MAX_IMPORT_BYTES:
            return fail(
                "ORDERSHEET_IMPORT_TOO_LARGE",
                f"文件过大，上限 {MAX_IMPORT_BYTES // (1024 * 1024)}MB",
                request=request,
                status=400,
            )

        before = _ordersheetAuditSnapshot(ordersheet)
        file_bytes = uploaded.read()
        try:
            result = applyOrdersheetImport(
                ordersheet=ordersheet,
                file_bytes=file_bytes,
                actor=request.user,
            )
        except OrdersheetImportError as exc:
            return fail(exc.code, exc.message, request=request, status=400)

        ordersheet = result["ordersheet"]
        recordAuditChanges(
            request,
            ordersheet,
            before,
            _ordersheetAuditSnapshot(ordersheet),
            target_label=f"Ordersheet#{ordersheet.id}",
            order=ordersheet.order,
        )
        data = OrdersheetSerializer(ordersheet, context={"request": request}).data
        data["warnings"] = result.get("warnings") or []
        return ok(data, message="导入成功", request=request)


class OrdersheetImageUploadView(APIView):
    permission_classes = [IsAuthenticated, RequirePermission]
    permission_code = "ordersheet.edit"
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, ordersheet_id):
        ordersheet = get_object_or_404(Ordersheet, pk=ordersheet_id)
        getOrderForUser(request.user, ordersheet.order_id)
        uploaded = request.FILES.get("file")
        if not uploaded:
            return fail(
                "VALIDATION_ERROR",
                "请上传图片文件",
                errors={"file": ["必填"]},
                request=request,
                status=400,
            )
        content_type = (getattr(uploaded, "content_type", "") or "").lower()
        if not content_type.startswith("image/"):
            return fail(
                "VALIDATION_ERROR",
                "仅支持图片文件",
                errors={"file": ["invalid type"]},
                request=request,
                status=400,
            )
        try:
            data, ctype, width, height, ext = compressUploadedImage(uploaded)
        except Exception:
            return fail(
                "VALIDATION_ERROR",
                "图片无法解析",
                errors={"file": ["unreadable"]},
                request=request,
                status=400,
            )
        name = (
            f"ordersheet_{ordersheet.id}_"
            f"{OrdersheetImage.objects.filter(ordersheet=ordersheet).count() + 1}{ext}"
        )
        image = OrdersheetImage(ordersheet=ordersheet, width=width, height=height)
        image.file.save(name, ContentFile(data), save=False)
        image.save()
        url = ""
        try:
            url = request.build_absolute_uri(image.file.url)
        except Exception:
            url = getattr(image.file, "url", "") or ""
        return ok(
            {"id": image.id, "url": url, "width": width, "height": height},
            message="已上传",
            request=request,
            status=201,
        )


class OrdersheetDocumentListView(APIView):
    permission_classes = [IsAuthenticated, RequirePermission]
    permission_code = "ordersheet.view"

    def get(self, request, order_id):
        order = getOrderForUser(request.user, order_id)
        qs = (
            StageAttachment.objects.filter(
                order=order,
                stage=Order.Stage.ORDER,
                display_zone=StageAttachment.DisplayZone.ORDERSHEET,
            )
            .select_related("uploaded_by", "reviewed_by")
            .order_by("-created_at", "-id")
        )
        data = StageAttachmentSerializer(qs, many=True, context={"request": request}).data
        return ok(data, request=request)


class OrdersheetDocumentDetailView(APIView):
    permission_classes = [IsAuthenticated, RequirePermission]
    permission_code = "ordersheet.delete"

    def delete(self, request, attachment_id):
        attachment = get_object_or_404(StageAttachment, pk=attachment_id)
        if attachment.display_zone != StageAttachment.DisplayZone.ORDERSHEET:
            return fail("NOT_FOUND", "资源不存在", request=request, status=404)
        getOrderForUser(request.user, attachment.order_id)
        if attachment.stage != Order.Stage.ORDER:
            return fail("NOT_FOUND", "资源不存在", request=request, status=404)

        storage_names = []
        if attachment.file:
            storage_names.append(attachment.file.name)
        if attachment.preview_pdf:
            storage_names.append(attachment.preview_pdf.name)
        with transaction.atomic():
            attachment.delete()
            scheduleStorageDeletesAfterCommit(storage_names)
        return ok({}, message="已删除", request=request)
