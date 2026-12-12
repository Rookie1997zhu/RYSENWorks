from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated

from apps.catalog.models import Product
from apps.catalog.serializers import ProductSerializer
from apps.common.permissions import CanOperateInventory, IsNotCustomerRole, RequirePermission
from apps.common.pagination import StandardPagination
from apps.common.response import fail, ok
from apps.inventory.models import StockItem, StockMovement

STOCK_ITEM_ORDERING_FIELDS = {
    "code": "product__code",
    "name": "product__name",
    "model_no": "model_no",
    "quantity": "quantity",
    "shelf_location": "shelf_location",
    "supplier_name": "supplier_name",
}


def applyStockItemOrdering(queryset, ordering_param: str):
    raw = (ordering_param or "").strip()
    if not raw:
        return queryset
    descending = raw.startswith("-")
    key = raw[1:] if descending else raw
    field = STOCK_ITEM_ORDERING_FIELDS.get(key)
    if not field:
        return queryset
    order_expr = f"-{field}" if descending else field
    return queryset.order_by(order_expr, "id")


def summarizeStock():
    """页头统计：全部在库物料 + 本月（当地时间）出入库笔数。"""
    items = StockItem.objects.filter(is_deleted=False).aggregate(
        item_count=Count("id"), total_quantity=Sum("quantity")
    )
    month_start = timezone.localtime().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    movements = StockMovement.objects.filter(created_at__gte=month_start).aggregate(
        month_in=Count("id", filter=Q(movement_type=StockMovement.MovementType.IN)),
        month_out=Count("id", filter=Q(movement_type=StockMovement.MovementType.OUT)),
    )
    return {
        "item_count": items["item_count"],
        "total_quantity": items["total_quantity"] or 0,
        **movements,
    }


class StockItemSerializer(serializers.ModelSerializer):
    product_detail = ProductSerializer(source="product", read_only=True)
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = StockItem
        fields = (
            "id",
            "product",
            "product_detail",
            "quantity",
            "specification",
            "model_no",
            "shelf_location",
            "supplier_name",
            "image",
            "image_url",
            "updated_at",
        )

    def get_image_url(self, obj):
        request = self.context.get("request")
        if obj.image and request:
            return request.build_absolute_uri(obj.image.url)
        if obj.image:
            return obj.image.url
        return ""


class StockMovementSerializer(serializers.ModelSerializer):
    product_detail = ProductSerializer(source="product", read_only=True)
    operated_by_name = serializers.CharField(source="operated_by.username", read_only=True)
    movement_type_label = serializers.CharField(source="get_movement_type_display", read_only=True)

    class Meta:
        model = StockMovement
        fields = (
            "id",
            "product",
            "product_detail",
            "movement_type",
            "movement_type_label",
            "quantity",
            "reason",
            "balance_after",
            "operated_by",
            "operated_by_name",
            "created_at",
        )
        read_only_fields = fields


class StockAdjustSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    movement_type = serializers.ChoiceField(choices=StockMovement.MovementType.choices)
    quantity = serializers.IntegerField(min_value=1)
    reason = serializers.CharField(max_length=500)

    def validate_reason(self, value):
        if not value.strip():
            raise serializers.ValidationError("出入库理由必填")
        return value.strip()


class StockCreateSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=64)
    name = serializers.CharField(max_length=200)
    model_no = serializers.CharField(max_length=200)
    quantity = serializers.IntegerField(min_value=0)
    shelf_location = serializers.CharField(max_length=200)
    supplier_name = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    reason = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    image = serializers.ImageField(required=True)

    MAX_IMAGE_BYTES = 5 * 1024 * 1024

    def validate_image(self, value):
        if value.size > self.MAX_IMAGE_BYTES:
            raise serializers.ValidationError("图片不能超过 5MB")
        return value

    def validate_code(self, value):
        code = value.strip()
        if not code:
            raise serializers.ValidationError("编号必填")
        return code

    def validate_name(self, value):
        name = value.strip()
        if not name:
            raise serializers.ValidationError("名称必填")
        return name

    def validate_model_no(self, value):
        model_no = (value or "").strip()
        if not model_no:
            raise serializers.ValidationError("型号必填")
        return model_no

    def validate_shelf_location(self, value):
        shelf = (value or "").strip()
        if not shelf:
            raise serializers.ValidationError("货架位置必填")
        return shelf

    def validate(self, attrs):
        quantity = attrs["quantity"]
        reason = (attrs.get("reason") or "").strip()
        if quantity > 0 and not reason:
            reason = "初始入库"
        attrs["reason"] = reason
        attrs["supplier_name"] = (attrs.get("supplier_name") or "").strip()
        return attrs


class StockUpdateSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=64)
    name = serializers.CharField(max_length=200)
    model_no = serializers.CharField(max_length=200)
    shelf_location = serializers.CharField(max_length=200)
    supplier_name = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    image = serializers.ImageField(required=False, allow_null=True)

    MAX_IMAGE_BYTES = 5 * 1024 * 1024

    def validate_image(self, value):
        if value is not None and value.size > self.MAX_IMAGE_BYTES:
            raise serializers.ValidationError("图片不能超过 5MB")
        return value

    def validate_code(self, value):
        code = value.strip()
        if not code:
            raise serializers.ValidationError("编号必填")
        return code

    def validate_name(self, value):
        name = value.strip()
        if not name:
            raise serializers.ValidationError("名称必填")
        return name

    def validate_model_no(self, value):
        model_no = (value or "").strip()
        if not model_no:
            raise serializers.ValidationError("型号必填")
        return model_no

    def validate_shelf_location(self, value):
        shelf = (value or "").strip()
        if not shelf:
            raise serializers.ValidationError("货架位置必填")
        return shelf

    def validate(self, attrs):
        attrs["supplier_name"] = (attrs.get("supplier_name") or "").strip()
        return attrs


class StockDeleteSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500)

    def validate_reason(self, value):
        reason = (value or "").strip()
        if not reason:
            raise serializers.ValidationError("删除理由必填")
        return reason


class StockItemViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = StockItem.objects.select_related("product").filter(is_deleted=False)
    serializer_class = StockItemSerializer
    permission_classes = [IsAuthenticated, IsNotCustomerRole]
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    pagination_class = StandardPagination
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_permissions(self):
        if self.action in ("adjust", "create_material", "update_material"):
            self.permission_code = "inventory.edit"
            return [IsAuthenticated(), RequirePermission()]
        if self.action == "delete_material":
            self.permission_code = "inventory.delete"
            return [IsAuthenticated(), RequirePermission()]
        self.permission_code = "inventory.view"
        return [IsAuthenticated(), RequirePermission()]

    def get_queryset(self):
        qs = super().get_queryset()
        search = (self.request.query_params.get("search") or "").strip()
        if search:
            qs = qs.filter(
                Q(product__code__icontains=search)
                | Q(product__name__icontains=search)
                | Q(model_no__icontains=search)
                | Q(shelf_location__icontains=search)
                | Q(supplier_name__icontains=search)
            )
        ordering = self.request.query_params.get("ordering")
        if ordering is not None:
            qs = applyStockItemOrdering(qs, ordering)
        return qs

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx["request"] = self.request
        return ctx

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        ctx = {"request": request}
        if page is not None:
            serializer = StockItemSerializer(page, many=True, context=ctx)
            response = self.get_paginated_response(serializer.data)
            response.data["data"]["summary"] = summarizeStock()
            return response
        return ok(StockItemSerializer(queryset, many=True, context=ctx).data, request=request)

    def retrieve(self, request, *args, **kwargs):
        return ok(
            self.get_serializer(self.get_object()).data,
            request=request,
        )

    @action(detail=False, methods=["post"], url_path="create")
    @transaction.atomic
    def create_material(self, request):
        serializer = StockCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        image = data.pop("image", None)
        product = Product.objects.create(code=data["code"], name=data["name"])
        stock = StockItem.objects.create(
            product=product,
            quantity=data["quantity"],
            model_no=data["model_no"],
            shelf_location=data["shelf_location"],
            supplier_name=data["supplier_name"],
            image=image,
        )

        movement = None
        if data["quantity"] > 0:
            movement = StockMovement.objects.create(
                product=product,
                movement_type=StockMovement.MovementType.IN,
                quantity=data["quantity"],
                reason=data["reason"],
                balance_after=stock.quantity,
                operated_by=request.user,
            )

        payload = {"stock": StockItemSerializer(stock, context={"request": request}).data}
        if movement is not None:
            payload["movement"] = StockMovementSerializer(movement).data
        return ok(payload, message="物料已创建", request=request, status=201)

    @action(detail=True, methods=["patch", "post"], url_path="update")
    @transaction.atomic
    def update_material(self, request, pk=None):
        stock = self.get_object()
        serializer = StockUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        product = stock.product
        product.code = data["code"]
        product.name = data["name"]
        product.save(update_fields=["code", "name"])
        stock.model_no = data["model_no"]
        stock.shelf_location = data["shelf_location"]
        stock.supplier_name = data["supplier_name"]
        update_fields = ["model_no", "shelf_location", "supplier_name", "updated_at"]
        if "image" in request.data or request.FILES.get("image"):
            image = data.get("image")
            if image is not None:
                if stock.image:
                    stock.image.delete(save=False)
                stock.image = image
                update_fields.append("image")
        stock.save(update_fields=update_fields)
        stock.refresh_from_db()
        return ok(
            StockItemSerializer(stock, context={"request": request}).data,
            message="物料已更新",
            request=request,
        )

    @action(detail=True, methods=["post"], url_path="delete")
    @transaction.atomic
    def delete_material(self, request, pk=None):
        stock = self.get_object()
        serializer = StockDeleteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reason = serializer.validated_data["reason"]
        qty = stock.quantity
        stock.is_deleted = True
        stock.delete_reason = reason
        stock.deleted_at = timezone.now()
        stock.deleted_by = request.user
        stock.quantity = 0
        stock.save(
            update_fields=[
                "is_deleted",
                "delete_reason",
                "deleted_at",
                "deleted_by",
                "quantity",
                "updated_at",
            ]
        )
        StockMovement.objects.create(
            product=stock.product,
            movement_type=StockMovement.MovementType.OUT,
            quantity=qty,
            reason=reason,
            balance_after=0,
            operated_by=request.user,
        )
        return ok({}, message="物料已删除", request=request)

    @action(detail=False, methods=["post"], url_path="adjust")
    @transaction.atomic
    def adjust(self, request):
        serializer = StockAdjustSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            product = Product.objects.get(pk=data["product_id"])
        except Product.DoesNotExist:
            return fail("NOT_FOUND", "产品不存在", request=request, status=404)

        stock, _ = StockItem.objects.select_for_update().get_or_create(product=product)
        if stock.is_deleted:
            return fail("NOT_FOUND", "物料已删除", request=request, status=404)
        qty = data["quantity"]
        if data["movement_type"] == StockMovement.MovementType.IN:
            stock.quantity += qty
        else:
            if stock.quantity < qty:
                return fail(
                    "INVENTORY_INSUFFICIENT",
                    "库存不足",
                    errors={"quantity": f"当前库存 {stock.quantity}"},
                    request=request,
                    status=400,
                )
            stock.quantity -= qty
        stock.save(update_fields=["quantity", "updated_at"])
        movement = StockMovement.objects.create(
            product=product,
            movement_type=data["movement_type"],
            quantity=qty,
            reason=data["reason"],
            balance_after=stock.quantity,
            operated_by=request.user,
        )
        return ok(
            {
                "stock": StockItemSerializer(stock, context={"request": request}).data,
                "movement": StockMovementSerializer(movement).data,
            },
            message="库存已更新",
            request=request,
        )


class StockMovementViewSet(mixins.ListModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    queryset = StockMovement.objects.select_related("product", "operated_by").all()
    serializer_class = StockMovementSerializer
    permission_classes = [IsAuthenticated, IsNotCustomerRole]
    pagination_class = StandardPagination
    http_method_names = ["get", "delete", "head", "options"]

    def get_permissions(self):
        if self.action == "destroy":
            self.permission_code = "inventory.delete"
            return [IsAuthenticated(), RequirePermission()]
        self.permission_code = "inventory.view"
        return [IsAuthenticated(), RequirePermission()]

    def get_queryset(self):
        qs = super().get_queryset()
        product_id = self.request.query_params.get("product_id")
        if product_id:
            qs = qs.filter(product_id=product_id)
        search = (self.request.query_params.get("search") or "").strip()
        if search:
            qs = qs.filter(
                Q(product__code__icontains=search)
                | Q(product__name__icontains=search)
                | Q(reason__icontains=search)
                | Q(operated_by__username__icontains=search)
            )
        return qs

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = self.get_serializer(queryset, many=True)
        return ok(serializer.data, request=request)

    def destroy(self, request, *args, **kwargs):
        movement = self.get_object()
        movement.delete()
        return ok({}, message="记录已删除", request=request)
