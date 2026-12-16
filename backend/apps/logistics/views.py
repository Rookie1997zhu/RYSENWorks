from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.common.permissions import (
    IsAdminRole,
    IsNotCustomerRole,
    RequirePermission,
)
from apps.audit.models import AuditLog
from apps.audit.services import recordAuditChanges
from apps.boms.serializers import compressUploadedImage
from apps.common.oss_storage import scheduleStorageDeletesAfterCommit
from apps.common.response import fail, ok
from apps.logistics.freight import calcAirFreight
from apps.logistics.models import CompanyProfile, FreightRate, Shipment, ShipmentItem, ShipmentPhoto
from apps.logistics.serializers import (
    CompanyProfileSerializer,
    FreightCalcInputSerializer,
    FreightRateSerializer,
    ShipmentSerializer,
)
from apps.orders.models import Order
from apps.ordersheets.prefill import readPrefillSource


def shipmentQueryset():
    return Shipment.objects.select_related(
        "customer",
        "end_customer",
        "order",
        "pre_pack_photo",
        "small_pack_photo",
        "large_pack_photo",
    ).prefetch_related(
        Prefetch(
            "items",
            queryset=ShipmentItem.objects.select_related("product_photo", "inbox_photo"),
        )
    )


class OrderShipmentListCreateView(APIView):
    permission_classes = [IsAuthenticated, RequirePermission]
    permission_map = {"GET": "shipment.view", "POST": "shipment.create"}

    def get(self, request, order_id):
        order = get_object_or_404(Order, pk=order_id)
        qs = shipmentQueryset().filter(order=order)
        data = ShipmentSerializer(qs, many=True, context={"request": request}).data
        return ok(data, request=request)

    def post(self, request, order_id):
        order = get_object_or_404(Order, pk=order_id)
        data = request.data.copy()
        source = readPrefillSource(data, "shipment")
        prefill = str(data.pop("prefill_from_ordersheet", "")).lower() in (
            "1",
            "true",
            "yes",
        )
        if source is None and prefill:
            source = "ordersheet"
        ser = ShipmentSerializer(
            data=data,
            context={
                "order": order,
                "request": request,
                "prefill_source": source,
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
        shipment = ser.save()
        return ok(
            ShipmentSerializer(shipment, context={"request": request}).data,
            message="已创建",
            request=request,
            status=201,
        )


class ShipmentDetailView(APIView):
    permission_classes = [IsAuthenticated, RequirePermission]
    permission_map = {"GET": "shipment.view", "PATCH": "shipment.edit", "DELETE": "shipment.delete"}

    def get(self, request, shipment_id):
        shipment = get_object_or_404(shipmentQueryset(), pk=shipment_id)
        return ok(
            ShipmentSerializer(shipment, context={"request": request}).data,
            request=request,
        )

    def patch(self, request, shipment_id):
        shipment = get_object_or_404(shipmentQueryset(), pk=shipment_id)
        ser = ShipmentSerializer(
            shipment,
            data=request.data,
            partial=True,
            context={"order": shipment.order, "request": request},
        )
        if not ser.is_valid():
            return fail(
                "VALIDATION_ERROR",
                "校验失败",
                errors=ser.errors,
                request=request,
                status=400,
            )
        shipment = ser.save()
        return ok(
            ShipmentSerializer(shipment, context={"request": request}).data,
            message="已更新",
            request=request,
        )

    def delete(self, request, shipment_id):
        shipment = get_object_or_404(Shipment, pk=shipment_id)
        if shipment.generation_status in (
            Shipment.GenerationStatus.PENDING,
            Shipment.GenerationStatus.PROCESSING,
        ):
            return fail(
                "LOGISTICS_GENERATION_BUSY",
                "单据正在生成中",
                request=request,
                status=409,
            )
        # 照片随出货单一起删；已生成的单据是阶段附件，保留在文件区
        photoNames = [photo.file.name for photo in shipment.photos.all() if photo.file]
        with transaction.atomic():
            recordAuditChanges(
                request,
                shipment,
                {"invoice_no": shipment.invoice_no, "transport_mode": shipment.transport_mode},
                {},
                action=AuditLog.Action.DELETE,
                target_label=shipment.invoice_no or f"#{shipment.id}",
                order=shipment.order,
            )
            shipment.delete()
            scheduleStorageDeletesAfterCommit(photoNames)
        return ok({}, message="已删除", request=request)


class ShipmentCalculateFreightView(APIView):
    permission_classes = [IsAuthenticated, RequirePermission]
    permission_code = "shipment.edit"

    def post(self, request, shipment_id):
        shipment = get_object_or_404(
            Shipment.objects.prefetch_related("items"), pk=shipment_id
        )
        if shipment.transport_mode != Shipment.TransportMode.AIR:
            return fail(
                "LOGISTICS_SEA_NO_FREIGHT",
                "海运不计运费",
                request=request,
                status=400,
            )
        ser = FreightCalcInputSerializer(data=request.data)
        if not ser.is_valid():
            # Fallback: derive from first item + shipment totals
            items = list(shipment.items.all())
            if not items:
                return fail(
                    "VALIDATION_ERROR",
                    "请提供计费参数或先录入明细",
                    errors=ser.errors,
                    request=request,
                    status=400,
                )
            first = items[0]
            payload = {
                "actual_weight": request.data.get("actual_weight")
                or sum((i.gross_weight or 0) for i in items),
                "length_cm": request.data.get("length_cm") or first.length_cm,
                "width_cm": request.data.get("width_cm") or first.width_cm,
                "height_cm": request.data.get("height_cm") or first.height_cm,
                "cartons": request.data.get("cartons")
                or sum((i.cartons or 0) for i in items),
                "payment_type": request.data.get("payment_type")
                or shipment.payment_type
                or Shipment.PaymentType.COLLECT,
            }
            ser = FreightCalcInputSerializer(data=payload)
            if not ser.is_valid():
                return fail(
                    "VALIDATION_ERROR",
                    "校验失败",
                    errors=ser.errors,
                    request=request,
                    status=400,
                )
        data = ser.validated_data
        payment_type = data.get("payment_type") or shipment.payment_type or "collect"
        try:
            result = calcAirFreight(
                data["actual_weight"],
                data["length_cm"],
                data["width_cm"],
                data["height_cm"],
                data["cartons"],
                payment_type,
            )
            # Also compute the other payment type for UI display
            other = (
                Shipment.PaymentType.PREPAID
                if payment_type == Shipment.PaymentType.COLLECT
                else Shipment.PaymentType.COLLECT
            )
            other_result = calcAirFreight(
                data["actual_weight"],
                data["length_cm"],
                data["width_cm"],
                data["height_cm"],
                data["cartons"],
                other,
            )
        except DjangoValidationError as exc:
            message = "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
            return fail("LOGISTICS_FREIGHT_INVALID", message, request=request, status=400)

        persist = bool(request.data.get("persist", False))
        if persist:
            shipment.actual_weight = result["actual_weight"]
            shipment.volume_weight = result["volume_weight"]
            shipment.chargeable_weight = result["chargeable_weight"]
            shipment.freight_amount = result["freight_amount"]
            shipment.freight_currency = result["freight_currency"]
            shipment.freight_basis = result["freight_basis"]
            shipment.payment_type = payment_type
            shipment.save(
                update_fields=[
                    "actual_weight",
                    "volume_weight",
                    "chargeable_weight",
                    "freight_amount",
                    "freight_currency",
                    "freight_basis",
                    "payment_type",
                    "updated_at",
                ]
            )

        return ok(
            {
                "selected": result,
                "collect": result if payment_type == "collect" else other_result,
                "prepaid": result if payment_type == "prepaid" else other_result,
            },
            request=request,
        )


class ShipmentGenerateDocumentsView(APIView):
    permission_classes = [IsAuthenticated, RequirePermission]
    permission_code = "shipment.edit"

    def post(self, request, shipment_id):
        shipment = get_object_or_404(
            Shipment.objects.prefetch_related("items"), pk=shipment_id
        )
        if not shipment.items.exists():
            return fail(
                "LOGISTICS_NO_ITEMS",
                "请先录入货物明细",
                request=request,
                status=400,
            )
        if shipment.generation_status in (
            Shipment.GenerationStatus.PENDING,
            Shipment.GenerationStatus.PROCESSING,
        ):
            return fail(
                "LOGISTICS_GENERATION_BUSY",
                "单据正在生成中",
                request=request,
                status=409,
            )
        shipment.generation_status = Shipment.GenerationStatus.PENDING
        shipment.generation_error = ""
        shipment.save(update_fields=["generation_status", "generation_error", "updated_at"])

        from apps.logistics.tasks import enqueue_shipment_document_generation

        enqueue_shipment_document_generation(shipment.id, request.user.id)
        return ok(
            {
                "shipment_id": shipment.id,
                "generation_status": shipment.generation_status,
            },
            message="已加入生成队列",
            request=request,
        )


class ShipmentPhotoUploadView(APIView):
    permission_classes = [IsAuthenticated, RequirePermission]
    permission_code = "shipment.edit"
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, shipment_id):
        shipment = get_object_or_404(Shipment, pk=shipment_id)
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
            data, _ctype, width, height, ext = compressUploadedImage(uploaded)
        except Exception:
            return fail(
                "VALIDATION_ERROR",
                "图片无法解析",
                errors={"file": ["unreadable"]},
                request=request,
                status=400,
            )
        name = f"shipment_{shipment.id}_{ShipmentPhoto.objects.filter(shipment=shipment).count() + 1}{ext}"
        image = ShipmentPhoto(shipment=shipment, width=width, height=height)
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


class ConsoleCompanyProfileView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def get(self, request):
        return ok(CompanyProfileSerializer(CompanyProfile.getSolo()).data, request=request)

    def put(self, request):
        profile = CompanyProfile.getSolo()
        before = CompanyProfileSerializer(profile).data
        serializer = CompanyProfileSerializer(profile, data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        recordAuditChanges(
            request, profile, before, serializer.data, fields=("name", "address", "contact", "phone")
        )
        return ok(serializer.data, message="已保存", request=request)


class ConsoleFreightRateListCreateView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def get(self, request):
        return ok(FreightRateSerializer(FreightRate.objects.all(), many=True).data, request=request)

    def post(self, request):
        serializer = FreightRateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        rate = serializer.save()
        recordAuditChanges(request, rate, {}, serializer.data, fields=FREIGHT_AUDIT_FIELDS, action="create")
        return ok(serializer.data, message="已新增", request=request, status=201)


class ConsoleFreightRateDetailView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def patch(self, request, rate_id):
        rate = get_object_or_404(FreightRate, pk=rate_id)
        before = FreightRateSerializer(rate).data
        serializer = FreightRateSerializer(rate, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        recordAuditChanges(request, rate, before, serializer.data, fields=FREIGHT_AUDIT_FIELDS)
        return ok(serializer.data, message="已保存", request=request)

    def delete(self, request, rate_id):
        rate = get_object_or_404(FreightRate, pk=rate_id)
        before = FreightRateSerializer(rate).data
        recordAuditChanges(request, rate, before, {}, fields=FREIGHT_AUDIT_FIELDS, action="delete")
        rate.delete()
        return ok({}, message="已删除", request=request)


FREIGHT_AUDIT_FIELDS = ("transport_mode", "payment_type", "weight_from", "weight_to", "amount", "currency")


class FreightRateListView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def get(self, request):
        qs = FreightRate.objects.all()
        mode = (request.query_params.get("transport_mode") or "").strip()
        pay = (request.query_params.get("payment_type") or "").strip()
        if mode:
            qs = qs.filter(transport_mode=mode)
        if pay:
            qs = qs.filter(payment_type=pay)
        return ok(FreightRateSerializer(qs, many=True).data, request=request)
