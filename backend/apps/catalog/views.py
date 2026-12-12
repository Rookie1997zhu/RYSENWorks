from django.db.models import Count, Q
from django.db.models.deletion import ProtectedError
from rest_framework import viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated

from apps.catalog.models import Customer, Product
from apps.catalog.serializers import (
    CustomerEndCustomersUpdateSerializer,
    CustomerSerializer,
    ProductSerializer,
)
from apps.common.pagination import StandardPagination
from apps.common.permission_registry import userHasPermission
from apps.common.permissions import IsAdminRole, IsNotCustomerRole, RequirePermission, isCustomerRole
from apps.common.response import fail, ok
from apps.orders.models import Order
from apps.orders.services import excludeSampleOrders


def attachActiveOrderCounts(items):
    """给客户列表的每一项附上未完成订单数（不含样品单）。"""
    rows = (
        excludeSampleOrders(Order.objects.filter(customer_id__in=[item["id"] for item in items]))
        .exclude(current_stage=Order.Stage.DONE)
        .values("customer_id")
        .annotate(total=Count("id"))
        .order_by()
    )
    counts = {row["customer_id"]: row["total"] for row in rows}
    for item in items:
        item["active_order_count"] = counts.get(item["id"], 0)


class CustomerViewSet(viewsets.ModelViewSet):
    queryset = Customer.objects.prefetch_related("end_customers").all()
    serializer_class = CustomerSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = StandardPagination

    def get_permissions(self):
        if self.action == "create":
            self.permission_code = "customer.create"
            return [IsAuthenticated(), RequirePermission()]
        if self.action == "destroy":
            self.permission_code = "customer.delete"
            return [IsAuthenticated(), RequirePermission()]
        return [IsAuthenticated()]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if isCustomerRole(user):
            if not user.customer_id:
                return qs.none()
            qs = qs.filter(pk=user.customer_id)

        search = (self.request.query_params.get("search") or "").strip()
        if search:
            qs = qs.filter(
                Q(name__icontains=search)
                | Q(name_ko__icontains=search)
                | Q(name_en__icontains=search)
                | Q(contact__icontains=search)
                | Q(phone__icontains=search)
            )
        return qs

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            data = serializer.data
            if not isCustomerRole(request.user):
                attachActiveOrderCounts(data)
            return self.get_paginated_response(data)
        serializer = self.get_serializer(queryset, many=True)
        return ok(serializer.data, request=request)

    def retrieve(self, request, *args, **kwargs):
        return ok(self.get_serializer(self.get_object()).data, request=request)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        if not serializer.is_valid():
            raise ValidationError(serializer.errors)
        serializer.save()
        return ok(serializer.data, message="创建成功", request=request, status=201)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        user = request.user

        if isCustomerRole(user):
            if not user.customer_id:
                return fail(
                    "CUSTOMER_NOT_BOUND",
                    "当前账号未绑定客户，无法维护最终客户",
                    request=request,
                    status=403,
                )
            # Only end_customers; ignore other profile fields from payload
            payload = {"end_customers": request.data.get("end_customers", [])}
            serializer = CustomerEndCustomersUpdateSerializer(
                instance, data=payload, partial=partial
            )
            serializer.is_valid(raise_exception=True)
            serializer.save()
            instance.refresh_from_db()
            return ok(
                CustomerSerializer(instance).data,
                message="更新成功",
                request=request,
            )

        if not userHasPermission(user, "customer.edit"):
            return fail(
                "PERMISSION_DENIED",
                "无权限修改客户",
                request=request,
                status=403,
            )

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
    permission_classes = [IsAuthenticated, IsNotCustomerRole]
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
        instance = self.get_object()
        instance.delete()
        return ok({}, message="删除成功", request=request)
