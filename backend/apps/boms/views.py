from django.core.files.base import ContentFile
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.models import AuditLog
from apps.audit.services import recordAuditChanges, snapshot, snapshotRows
from apps.boms.import_parser import MAX_IMPORT_BYTES, BomImportError
from apps.boms.import_service import applyBomImport
from apps.boms.models import Bom, BomImage, BomSmartImport
from apps.boms.serializers import BomSerializer, BomSmartImportSerializer, compressUploadedImage
from apps.boms.smart_extract import BomSmartExtractError
from apps.boms.smart_import_service import (
    cancelBomSmartImport,
    confirmBomSmartImport,
    createBomSmartImport,
    retryBomSmartImport,
    updateBomSmartImportPreview,
)
from apps.boms.tasks import enqueue_bom_document_generation
from apps.common.gotenberg_convert import is_convertible_filename
from apps.common.oss_storage import scheduleStorageDeletesAfterCommit
from apps.common.permissions import STAGE_PURCHASE, RequirePermission, canUploadOrAdvance, isCustomerRole
from apps.common.response import fail, ok
from apps.orders.access import getOrderForUser
from apps.ordersheets.prefill import readPrefillSource
from apps.orders.models import Order, StageAttachment
from apps.orders.serializers import StageAttachmentSerializer
from apps.orders.tasks import enqueue_attachment_pdf_conversion

BOM_DOCUMENT_EXTENSIONS = {".xlsx", ".xls", ".csv"}
BOM_AUDIT_FIELDS = ("title", "version", "status", "plan_quantity", "sale_price", "exchange_rate")
BOM_ITEM_AUDIT_FIELDS = ("part_name", "quantity", "unit_price", "amount")


def _bomAuditSnapshot(bom):
    values = snapshot(bom, BOM_AUDIT_FIELDS)
    values.update(snapshotRows(bom.items.all(), "line_no", BOM_ITEM_AUDIT_FIELDS, "items"))
    return values


def _bom_document_extension(filename: str) -> str:
    name = (filename or "").lower()
    for ext in BOM_DOCUMENT_EXTENSIONS:
        if name.endswith(ext):
            return ext
    return ""


class OrderBomListCreateView(APIView):
    permission_classes = [IsAuthenticated, RequirePermission]
    permission_map = {"GET": "bom.view", "POST": "bom.create"}

    def get(self, request, order_id):
        order = get_object_or_404(Order, pk=order_id)
        qs = (
            Bom.objects.filter(order=order)
            .prefetch_related("items", "items__image", "items__stock_item__product")
            .select_related("order")
        )
        data = BomSerializer(qs, many=True, context={"request": request}).data
        return ok(data, request=request)

    def post(self, request, order_id):
        order = get_object_or_404(Order, pk=order_id)
        ser = BomSerializer(
            data=request.data,
            context={
                "order": order,
                "request": request,
                "prefill_source": readPrefillSource(request.data, "bom"),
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
        bom = ser.save()
        bom = (
            Bom.objects.filter(pk=bom.pk)
            .prefetch_related("items", "items__image", "items__stock_item__product")
            .select_related("order")
            .first()
        )
        return ok(
            BomSerializer(bom, context={"request": request}).data,
            message="已创建",
            request=request,
            status=201,
        )


class BomDetailView(APIView):
    permission_classes = [IsAuthenticated, RequirePermission]
    permission_map = {"GET": "bom.view", "PATCH": "bom.edit", "DELETE": "bom.delete"}

    def _getBom(self, bom_id):
        return get_object_or_404(
            Bom.objects.prefetch_related(
                "items", "items__image", "items__stock_item__product"
            ).select_related("order"),
            pk=bom_id,
        )

    def get(self, request, bom_id):
        bom = self._getBom(bom_id)
        return ok(BomSerializer(bom, context={"request": request}).data, request=request)

    def patch(self, request, bom_id):
        bom = self._getBom(bom_id)
        before = _bomAuditSnapshot(bom)
        ser = BomSerializer(
            bom,
            data=request.data,
            partial=True,
            context={"order": bom.order, "request": request},
        )
        if not ser.is_valid():
            return fail(
                "VALIDATION_ERROR",
                "校验失败",
                errors=ser.errors,
                request=request,
                status=400,
            )
        bom = ser.save()
        bom = self._getBom(bom.id)
        recordAuditChanges(
            request, bom, before, _bomAuditSnapshot(bom), target_label=bom.title, order=bom.order
        )
        return ok(
            BomSerializer(bom, context={"request": request}).data,
            message="已更新",
            request=request,
        )

    def delete(self, request, bom_id):
        bom = self._getBom(bom_id)
        recordAuditChanges(
            request,
            bom,
            _bomAuditSnapshot(bom),
            {},
            action=AuditLog.Action.DELETE,
            target_label=bom.title,
            order=bom.order,
        )
        bom.delete()
        return ok({}, message="已删除", request=request)


class BomImageUploadView(APIView):
    permission_classes = [IsAuthenticated, RequirePermission]
    permission_code = "bom.edit"
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, bom_id):
        bom = get_object_or_404(Bom, pk=bom_id)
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
        name = f"bom_{bom.id}_{BomImage.objects.filter(bom=bom).count() + 1}{ext}"
        image = BomImage(bom=bom, width=width, height=height)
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


class BomGenerateDocumentView(APIView):
    permission_classes = [IsAuthenticated, RequirePermission]
    permission_code = "bom.edit"

    def post(self, request, bom_id):
        bom = get_object_or_404(
            Bom.objects.prefetch_related("items"), pk=bom_id
        )
        if not bom.items.exists():
            return fail(
                "BOM_NO_ITEMS",
                "请先录入物料明细",
                request=request,
                status=400,
            )
        if bom.generation_status in (
            Bom.GenerationStatus.PENDING,
            Bom.GenerationStatus.PROCESSING,
        ):
            return fail(
                "BOM_GENERATION_BUSY",
                "BOM 正在生成中",
                request=request,
                status=409,
            )
        bom.generation_status = Bom.GenerationStatus.PENDING
        bom.generation_error = ""
        bom.save(update_fields=["generation_status", "generation_error", "updated_at"])

        enqueue_bom_document_generation(bom.id, request.user.id)
        return ok(
            {"bom_id": bom.id, "generation_status": bom.generation_status},
            message="已加入生成队列",
            request=request,
        )


class BomDocumentListCreateView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]
    permission_map = {"GET": "bom.view"}

    def get_permissions(self):
        if self.request.method == "GET":
            return [IsAuthenticated(), RequirePermission()]
        return [IsAuthenticated()]

    def get(self, request, order_id):
        order = getOrderForUser(request.user, order_id)
        qs = (
            StageAttachment.objects.filter(
                order=order,
                stage=Order.Stage.PURCHASE,
                display_zone=StageAttachment.DisplayZone.BOM,
            )
            .select_related("uploaded_by", "reviewed_by")
            .order_by("-created_at", "-id")
        )
        data = StageAttachmentSerializer(qs, many=True, context={"request": request}).data
        return ok(data, request=request)

    def post(self, request, order_id):
        if isCustomerRole(request.user):
            return fail("AUTH_FORBIDDEN", "无权导入 BOM", request=request, status=403)
        if not canUploadOrAdvance(request.user, STAGE_PURCHASE):
            return fail("AUTH_FORBIDDEN", "无权在采购阶段导入 BOM", request=request, status=403)
        order = getOrderForUser(request.user, order_id)
        upload = request.FILES.get("file")
        if not upload:
            return fail(
                "VALIDATION_ERROR",
                "请上传文件",
                errors={"file": "必填"},
                request=request,
                status=400,
            )
        if not _bom_document_extension(upload.name):
            return fail(
                "VALIDATION_ERROR",
                "仅支持 xlsx / xls / csv",
                errors={"file": "invalid type"},
                request=request,
                status=400,
            )

        needs_conversion = is_convertible_filename(upload.name)
        conversion_status = (
            StageAttachment.ConversionStatus.PENDING
            if needs_conversion
            else StageAttachment.ConversionStatus.NOT_REQUIRED
        )
        with transaction.atomic():
            attachment = StageAttachment.objects.create(
                order=order,
                stage=Order.Stage.PURCHASE,
                file=upload,
                original_name=upload.name,
                is_image=False,
                display_zone=StageAttachment.DisplayZone.BOM,
                conversion_status=conversion_status,
                review_status=StageAttachment.ReviewStatus.NONE,
                uploaded_by=request.user,
            )
            attachment_id = attachment.pk

            if needs_conversion:

                def _enqueue_conversion():
                    try:
                        enqueue_attachment_pdf_conversion(attachment_id)
                    except Exception:
                        StageAttachment.objects.filter(pk=attachment_id).update(
                            conversion_status=StageAttachment.ConversionStatus.FAILED,
                            conversion_error="预览任务入队失败",
                        )

                transaction.on_commit(_enqueue_conversion)

        attachment = (
            StageAttachment.objects.select_related("uploaded_by", "reviewed_by")
            .filter(pk=attachment_id)
            .first()
        )
        return ok(
            StageAttachmentSerializer(attachment, context={"request": request}).data,
            message="已导入",
            request=request,
            status=201,
        )


class BomDocumentDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, attachment_id):
        if isCustomerRole(request.user):
            return fail("AUTH_FORBIDDEN", "无权删除 BOM 文件", request=request, status=403)
        if not canUploadOrAdvance(request.user, STAGE_PURCHASE):
            return fail("AUTH_FORBIDDEN", "无权删除 BOM 文件", request=request, status=403)
        attachment = get_object_or_404(StageAttachment, pk=attachment_id)
        if attachment.display_zone != StageAttachment.DisplayZone.BOM:
            return fail("NOT_FOUND", "资源不存在", request=request, status=404)
        # 通过 getOrderForUser 校验订单归属（客户边界；内部角色可通过）
        getOrderForUser(request.user, attachment.order_id)
        if attachment.stage != Order.Stage.PURCHASE:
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


class BomImportDocumentView(APIView):
    """Upload xlsx to create a new BOM draft."""

    permission_classes = [IsAuthenticated, RequirePermission]
    permission_code = "bom.create"
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, order_id):
        order = getOrderForUser(request.user, order_id)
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
                "BOM_IMPORT_INVALID_TEMPLATE",
                "仅支持 .xlsx 文件",
                request=request,
                status=400,
            )
        size = getattr(uploaded, "size", None)
        if size is not None and size > MAX_IMPORT_BYTES:
            return fail(
                "BOM_IMPORT_TOO_LARGE",
                f"文件过大，上限 {MAX_IMPORT_BYTES // (1024 * 1024)}MB",
                request=request,
                status=400,
            )
        try:
            file_bytes = uploaded.read()
            from apps.boms.import_parser import detectBomWorkbookKind

            kind = detectBomWorkbookKind(file_bytes)
            if kind != "standard":
                return fail(
                    "BOM_IMPORT_NONSTANDARD",
                    "表格格式与标准 BOM 模板不一致，请使用智能导入",
                    request=request,
                    status=400,
                )
            result = applyBomImport(
                order=order, file_bytes=file_bytes, actor=request.user
            )
        except BomImportError as exc:
            return fail(exc.code, exc.message, request=request, status=400)

        bom = result["bom"]
        data = BomSerializer(bom, context={"request": request}).data
        data["warnings"] = result.get("warnings") or []
        return ok(
            data,
            message="导入成功，已创建 BOM 草稿",
            request=request,
            status=201,
        )


def _smartImportForOrder(order, import_id: int) -> BomSmartImport | None:
    return BomSmartImport.objects.filter(order=order, pk=import_id).first()


class BomSmartImportListCreateView(APIView):
    """Upload xlsx/pdf for smart BOM extract, or list jobs for an order."""

    permission_classes = [IsAuthenticated, RequirePermission]
    permission_map = {"GET": "bom.create", "POST": "bom.create"}
    parser_classes = [MultiPartParser, FormParser]

    def get(self, request, order_id):
        order = getOrderForUser(request.user, order_id)
        qs = BomSmartImport.objects.filter(order=order).order_by("-id")[:50]
        data = BomSmartImportSerializer(qs, many=True).data
        return ok(data, request=request)

    def post(self, request, order_id):
        order = getOrderForUser(request.user, order_id)
        uploaded = request.FILES.get("file")
        if not uploaded:
            return fail(
                "VALIDATION_ERROR",
                "请上传 .xlsx 或 .pdf 文件",
                errors={"file": ["必填"]},
                request=request,
                status=400,
            )
        size = getattr(uploaded, "size", None)
        if size is not None and size > MAX_IMPORT_BYTES:
            return fail(
                "BOM_IMPORT_TOO_LARGE",
                f"文件过大，上限 {MAX_IMPORT_BYTES // (1024 * 1024)}MB",
                request=request,
                status=400,
            )
        try:
            job = createBomSmartImport(
                order=order, uploaded=uploaded, actor=request.user
            )
        except BomSmartExtractError as exc:
            return fail(exc.code, exc.message, request=request, status=400)
        return ok(
            BomSmartImportSerializer(job).data,
            message="已上传，正在识别",
            request=request,
            status=201,
        )


class BomSmartImportDetailView(APIView):
    permission_classes = [IsAuthenticated, RequirePermission]
    permission_code = "bom.create"

    def get(self, request, order_id, import_id):
        order = getOrderForUser(request.user, order_id)
        job = _smartImportForOrder(order, import_id)
        if job is None:
            return fail("NOT_FOUND", "导入任务不存在", request=request, status=404)
        return ok(BomSmartImportSerializer(job).data, request=request)

    def patch(self, request, order_id, import_id):
        order = getOrderForUser(request.user, order_id)
        job = _smartImportForOrder(order, import_id)
        if job is None:
            return fail("NOT_FOUND", "导入任务不存在", request=request, status=404)
        preview = request.data.get("preview")
        if not isinstance(preview, dict):
            return fail(
                "VALIDATION_ERROR",
                "preview 必须为对象",
                request=request,
                status=400,
            )
        try:
            job = updateBomSmartImportPreview(job=job, preview=preview)
        except BomSmartExtractError as exc:
            return fail(exc.code, exc.message, request=request, status=400)
        return ok(BomSmartImportSerializer(job).data, message="预览已更新", request=request)


class BomSmartImportConfirmView(APIView):
    permission_classes = [IsAuthenticated, RequirePermission]
    permission_code = "bom.create"

    def post(self, request, order_id, import_id):
        order = getOrderForUser(request.user, order_id)
        job = _smartImportForOrder(order, import_id)
        if job is None:
            return fail("NOT_FOUND", "导入任务不存在", request=request, status=404)
        try:
            bom = confirmBomSmartImport(job=job, actor=request.user)
        except BomSmartExtractError as exc:
            return fail(exc.code, exc.message, request=request, status=400)
        data = BomSerializer(bom, context={"request": request}).data
        data["smart_import_id"] = import_id
        return ok(
            data,
            message="已确认并创建 BOM 草稿",
            request=request,
            status=201,
        )


class BomSmartImportCancelView(APIView):
    permission_classes = [IsAuthenticated, RequirePermission]
    permission_code = "bom.create"

    def post(self, request, order_id, import_id):
        order = getOrderForUser(request.user, order_id)
        job = _smartImportForOrder(order, import_id)
        if job is None:
            return fail("NOT_FOUND", "导入任务不存在", request=request, status=404)
        try:
            job = cancelBomSmartImport(job=job)
        except BomSmartExtractError as exc:
            return fail(exc.code, exc.message, request=request, status=400)
        return ok(BomSmartImportSerializer(job).data, message="已取消", request=request)


class BomSmartImportRetryView(APIView):
    permission_classes = [IsAuthenticated, RequirePermission]
    permission_code = "bom.create"

    def post(self, request, order_id, import_id):
        order = getOrderForUser(request.user, order_id)
        job = _smartImportForOrder(order, import_id)
        if job is None:
            return fail("NOT_FOUND", "导入任务不存在", request=request, status=404)
        try:
            job = retryBomSmartImport(job=job)
        except BomSmartExtractError as exc:
            return fail(exc.code, exc.message, request=request, status=400)
        return ok(
            BomSmartImportSerializer(job).data,
            message="已重新排队识别",
            request=request,
        )
