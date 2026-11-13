from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from apps.common.oss_storage import scheduleStorageDeletesAfterCommit
from apps.ordersheets.models import Ordersheet, OrdersheetImage, OrdersheetItem


def toDecimal(value, default="0") -> Decimal:
    if value is None or value == "":
        return Decimal(default)
    return Decimal(str(value))


def defaultCustomerDisplay(order) -> str:
    customer = getattr(order, "customer", None)
    end_customer = getattr(order, "end_customer", None)
    customer_name = ""
    if customer:
        customer_name = (customer.name_en or "").strip() or (customer.name or "").strip()
    end_name = ""
    if end_customer:
        end_name = (
            (getattr(end_customer, "name_en", "") or "").strip()
            or (getattr(end_customer, "name_ko", "") or "").strip()
            or (getattr(end_customer, "name", "") or "").strip()
        )
    if customer_name and end_name:
        return f"{customer_name}({end_name})"
    return customer_name or end_name or ""


class OrdersheetItemSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(required=False, allow_null=True)
    image_id = serializers.IntegerField(required=False, allow_null=True)
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = OrdersheetItem
        fields = (
            "id",
            "line_no",
            "description",
            "model_no",
            "quantity",
            "spare_quantity",
            "note_link",
            "image_id",
            "image_url",
        )
        read_only_fields = ("image_url",)

    def get_image_url(self, obj):
        request = self.context.get("request")
        if not obj.image_id or not obj.image or not obj.image.file:
            return ""
        try:
            url = obj.image.file.url
        except Exception:
            return ""
        if request:
            return request.build_absolute_uri(url)
        return url


class OrdersheetSerializer(serializers.ModelSerializer):
    items = OrdersheetItemSerializer(many=True, required=False)
    order_no = serializers.CharField(source="order.order_no", read_only=True)

    class Meta:
        model = Ordersheet
        fields = (
            "id",
            "order",
            "order_no",
            "customer_display",
            "order_date",
            "export_date",
            "note",
            "design_issue",
            "status",
            "generation_status",
            "generation_error",
            "items",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "order",
            "order_no",
            "generation_status",
            "generation_error",
            "created_at",
            "updated_at",
        )

    def _resolveImage(self, ordersheet, image_id):
        if image_id is None:
            return None
        try:
            return OrdersheetImage.objects.get(pk=image_id, ordersheet=ordersheet)
        except OrdersheetImage.DoesNotExist as exc:
            raise serializers.ValidationError(
                {"image_id": f"图片不存在或不属于当前 Ordersheet: {image_id}"}
            ) from exc

    def _gcOrphanImages(self, ordersheet):
        used = set(
            ordersheet.items.exclude(image_id=None).values_list("image_id", flat=True)
        )
        orphans = list(ordersheet.images.exclude(id__in=used))
        names = [o.file.name for o in orphans if o.file]
        if orphans:
            OrdersheetImage.objects.filter(id__in=[o.id for o in orphans]).delete()
            scheduleStorageDeletesAfterCommit(names)

    def _syncItems(self, ordersheet, items):
        keep_ids = []
        for idx, raw in enumerate(items, start=1):
            payload = dict(raw)
            item_id = payload.pop("id", None)
            image_id = payload.pop("image_id", serializers.empty)
            payload.pop("image_url", None)
            payload["line_no"] = payload.get("line_no") or idx
            payload["quantity"] = toDecimal(payload.get("quantity"))
            payload["spare_quantity"] = toDecimal(payload.get("spare_quantity"))
            payload["description"] = (payload.get("description") or "")[:300]
            payload["model_no"] = (payload.get("model_no") or "")[:200]
            payload["note_link"] = (payload.get("note_link") or "")[:500]

            if item_id:
                try:
                    item = ordersheet.items.get(pk=item_id)
                except OrdersheetItem.DoesNotExist as exc:
                    raise serializers.ValidationError(
                        {"items": f"明细不存在: {item_id}"}
                    ) from exc
                for key, value in payload.items():
                    setattr(item, key, value)
                if image_id is not serializers.empty:
                    item.image = self._resolveImage(ordersheet, image_id)
                item.save()
                keep_ids.append(item.id)
            else:
                image = None
                if image_id is not serializers.empty:
                    image = self._resolveImage(ordersheet, image_id)
                item = OrdersheetItem.objects.create(
                    ordersheet=ordersheet, image=image, **payload
                )
                keep_ids.append(item.id)
        ordersheet.items.exclude(id__in=keep_ids).delete()
        self._gcOrphanImages(ordersheet)

    def _applyDefaults(self, validated_data, order):
        if not validated_data.get("customer_display"):
            validated_data["customer_display"] = defaultCustomerDisplay(order)
        if not validated_data.get("order_date"):
            validated_data["order_date"] = order.start_date or timezone.localdate()
        if not validated_data.get("export_date"):
            validated_data["export_date"] = order.delivery_date

    @transaction.atomic
    def create(self, validated_data):
        items = validated_data.pop("items", [])
        order = self.context["order"]
        user = self.context.get("request").user if self.context.get("request") else None
        self._applyDefaults(validated_data, order)
        ordersheet = Ordersheet.objects.create(
            order=order, created_by=user, **validated_data
        )
        if items:
            self._syncItems(ordersheet, items)
        return ordersheet

    @transaction.atomic
    def update(self, instance, validated_data):
        items = validated_data.pop("items", serializers.empty)
        for key, value in validated_data.items():
            setattr(instance, key, value)
        instance.save()
        if items is not serializers.empty:
            self._syncItems(instance, items)
        return instance
