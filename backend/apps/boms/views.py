from django.core.files.base import ContentFile
from django.shortcuts import get_object_or_404
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.views import APIView

from apps.boms.models import Bom, BomImage
from apps.boms.serializers import BomSerializer, compressUploadedImage
from apps.boms.tasks import enqueue_bom_document_generation
from apps.common.permissions import STAGE_PURCHASE, IsNotCustomerRole, canUploadOrAdvance
from apps.common.response import fail, ok
from apps.orders.models import Order


class CanWritePurchase(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and canUploadOrAdvance(request.user, STAGE_PURCHASE)
        )


class OrderBomListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), CanWritePurchase()]
        return [IsAuthenticated(), IsNotCustomerRole()]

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
    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.request.method in ("PATCH", "DELETE"):
            return [IsAuthenticated(), CanWritePurchase()]
        return [IsAuthenticated(), IsNotCustomerRole()]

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
        return ok(
            BomSerializer(bom, context={"request": request}).data,
            message="已更新",
            request=request,
        )

    def delete(self, request, bom_id):
        bom = get_object_or_404(Bom, pk=bom_id)
        bom.delete()
        return ok({}, message="已删除", request=request)


class BomImageUploadView(APIView):
    permission_classes = [IsAuthenticated, CanWritePurchase]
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
    permission_classes = [IsAuthenticated, CanWritePurchase]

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
