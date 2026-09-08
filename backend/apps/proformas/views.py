from django.core.files.base import ContentFile
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.views import APIView

from apps.boms.serializers import compressUploadedImage
from apps.common.oss_storage import scheduleStorageDeletesAfterCommit
from apps.common.permissions import (
    STAGE_ORDER,
    IsNotCustomerRole,
    canUploadOrAdvance,
    isCustomerRole,
)
from apps.common.response import fail, ok
from apps.orders.access import getOrderForUser
from apps.orders.models import Order, StageAttachment
from apps.orders.serializers import StageAttachmentSerializer
from apps.proformas.models import ProformaImage, ProformaInvoice
from apps.proformas.serializers import ProformaInvoiceSerializer
from apps.proformas.tasks import enqueue_proforma_document_generation


class CanWriteOrderStage(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and canUploadOrAdvance(request.user, STAGE_ORDER)
        )


class OrderProformaListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), CanWriteOrderStage()]
        return [IsAuthenticated(), IsNotCustomerRole()]

    def get(self, request, order_id):
        order = getOrderForUser(request.user, order_id)
        qs = (
            ProformaInvoice.objects.filter(order=order)
            .prefetch_related("items", "items__image", "items__stock_item__product")
            .select_related("order", "customer")
        )
        data = ProformaInvoiceSerializer(qs, many=True, context={"request": request}).data
        return ok(data, request=request)

    def post(self, request, order_id):
        order = getOrderForUser(request.user, order_id)
        ser = ProformaInvoiceSerializer(
            data=request.data, context={"order": order, "request": request}
        )
        if not ser.is_valid():
            return fail(
                "VALIDATION_ERROR",
                "校验失败",
                errors=ser.errors,
                request=request,
                status=400,
            )
        proforma = ser.save()
        proforma = (
            ProformaInvoice.objects.filter(pk=proforma.pk)
            .prefetch_related("items", "items__image", "items__stock_item__product")
            .select_related("order", "customer")
            .first()
        )
        return ok(
            ProformaInvoiceSerializer(proforma, context={"request": request}).data,
            message="已创建",
            request=request,
            status=201,
        )


class ProformaDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.request.method in ("PATCH", "DELETE"):
            return [IsAuthenticated(), CanWriteOrderStage()]
        return [IsAuthenticated(), IsNotCustomerRole()]

    def _getProforma(self, request, proforma_id):
        proforma = get_object_or_404(
            ProformaInvoice.objects.prefetch_related(
                "items", "items__image", "items__stock_item__product"
            ).select_related("order", "customer"),
            pk=proforma_id,
        )
        getOrderForUser(request.user, proforma.order_id)
        return proforma

    def get(self, request, proforma_id):
        proforma = self._getProforma(request, proforma_id)
        return ok(
            ProformaInvoiceSerializer(proforma, context={"request": request}).data,
            request=request,
        )

    def patch(self, request, proforma_id):
        proforma = self._getProforma(request, proforma_id)
        ser = ProformaInvoiceSerializer(
            proforma,
            data=request.data,
            partial=True,
            context={"order": proforma.order, "request": request},
        )
        if not ser.is_valid():
            return fail(
                "VALIDATION_ERROR",
                "校验失败",
                errors=ser.errors,
                request=request,
                status=400,
            )
        proforma = ser.save()
        proforma = self._getProforma(request, proforma.id)
        return ok(
            ProformaInvoiceSerializer(proforma, context={"request": request}).data,
            message="已更新",
            request=request,
        )

    def delete(self, request, proforma_id):
        proforma = self._getProforma(request, proforma_id)
        proforma.delete()
        return ok({}, message="已删除", request=request)


class ProformaGenerateDocumentView(APIView):
    permission_classes = [IsAuthenticated, CanWriteOrderStage]

    def post(self, request, proforma_id):
        proforma = get_object_or_404(
            ProformaInvoice.objects.prefetch_related("items"), pk=proforma_id
        )
        getOrderForUser(request.user, proforma.order_id)
        if not proforma.items.exists():
            return fail(
                "PROFORMA_NO_ITEMS",
                "请先录入商品明细",
                request=request,
                status=400,
            )
        if proforma.generation_status in (
            ProformaInvoice.GenerationStatus.PENDING,
            ProformaInvoice.GenerationStatus.PROCESSING,
        ):
            return fail(
                "PROFORMA_GENERATION_BUSY",
                "Proforma Invoice 正在生成中",
                request=request,
                status=409,
            )
        proforma.generation_status = ProformaInvoice.GenerationStatus.PENDING
        proforma.generation_error = ""
        proforma.save(update_fields=["generation_status", "generation_error", "updated_at"])
        enqueue_proforma_document_generation(proforma.id, request.user.id)
        return ok(
            {
                "proforma_id": proforma.id,
                "generation_status": proforma.generation_status,
            },
            message="已加入生成队列",
            request=request,
        )


class ProformaImageUploadView(APIView):
    permission_classes = [IsAuthenticated, CanWriteOrderStage]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, proforma_id):
        proforma = get_object_or_404(ProformaInvoice, pk=proforma_id)
        getOrderForUser(request.user, proforma.order_id)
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
            f"pi_{proforma.id}_{ProformaImage.objects.filter(proforma=proforma).count() + 1}{ext}"
        )
        image = ProformaImage(proforma=proforma, width=width, height=height)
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


class ProformaDocumentListView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def get(self, request, order_id):
        order = getOrderForUser(request.user, order_id)
        qs = (
            StageAttachment.objects.filter(
                order=order,
                stage=Order.Stage.ORDER,
                display_zone=StageAttachment.DisplayZone.PROFORMA,
            )
            .select_related("uploaded_by", "reviewed_by")
            .order_by("-created_at", "-id")
        )
        data = StageAttachmentSerializer(qs, many=True, context={"request": request}).data
        return ok(data, request=request)


class ProformaDocumentDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, attachment_id):
        if isCustomerRole(request.user):
            return fail("AUTH_FORBIDDEN", "无权删除 PI 文件", request=request, status=403)
        if not canUploadOrAdvance(request.user, STAGE_ORDER):
            return fail("AUTH_FORBIDDEN", "无权删除 PI 文件", request=request, status=403)
        attachment = get_object_or_404(StageAttachment, pk=attachment_id)
        if attachment.display_zone != StageAttachment.DisplayZone.PROFORMA:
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
