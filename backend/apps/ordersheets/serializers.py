from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from apps.common.oss_storage import scheduleStorageDeletesAfterCommit
from apps.ordersheets.models import (
    Ordersheet,
    OrdersheetImage,
    OrdersheetItem,
    OrdersheetItemImage,
)


def toDecimal(value, default="0") -> Decimal:
    if value is None or value == "":
        return Decimal(default)
    return Decimal(str(value))


def defaultCustomerName(order) -> str:
    customer = getattr(order, "customer", None)
    if not customer:
        return ""
    return (customer.name_en or "").strip() or (customer.name or "").strip()


def defaultEndCustomerName(order) -> str:
    end_customer = getattr(order, "end_customer", None)
    if not end_customer:
        return ""
    return (
        (getattr(end_customer, "name_en", "") or "").strip()
        or (getattr(end_customer, "name_ko", "") or "").strip()
        or (getattr(end_customer, "name", "") or "").strip()
    )


def defaultCustomerDisplay(order) -> str:
    customer_name = defaultCustomerName(order)
    end_name = defaultEndCustomerName(order)
    if customer_name and end_name:
        return f"{customer_name}({end_name})"
    return customer_name or end_name or ""


class OrdersheetItemSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(required=False, allow_null=True)
    image_id = serializers.IntegerField(required=False, allow_null=True)
    image_url = serializers.SerializerMethodField()
    extra_image_ids = serializers.ListField(
        child=serializers.IntegerField(), required=False, allow_empty=True
    )
    extra_image_urls = serializers.SerializerMethodField()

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
            "hs_code",
            "picture_text",
            "image_id",
            "image_url",
            "extra_image_ids",
            "extra_image_urls",
        )
        read_only_fields = ("image_url", "extra_image_urls")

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

    def get_extra_image_urls(self, obj):
        request = self.context.get("request")
        urls = []
        for link in obj.extra_images.select_related("image").all():
            if not link.image_id or not link.image or not link.image.file:
                continue
            try:
                url = link.image.file.url
            except Exception:
                continue
            if request:
                url = request.build_absolute_uri(url)
            urls.append(url)
        return urls

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["extra_image_ids"] = list(
            instance.extra_images.order_by("sort_order", "id").values_list(
                "image_id", flat=True
            )
        )
        return data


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
            "end_customer_display",
            "order_date",
            "export_date",
            "export_method",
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

    def _syncExtraImages(self, item, image_ids, ordersheet):
        item.extra_images.all().delete()
        for sort_order, image_id in enumerate(image_ids or [], start=1):
            image = self._resolveImage(ordersheet, image_id)
            if image is None:
                continue
            OrdersheetItemImage.objects.create(
                item=item, image=image, sort_order=sort_order
            )

    def _gcOrphanImages(self, ordersheet):
        used = set(
            ordersheet.items.exclude(image_id=None).values_list("image_id", flat=True)
        )
        used.update(
            OrdersheetItemImage.objects.filter(item__ordersheet=ordersheet).values_list(
                "image_id", flat=True
            )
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
            extra_image_ids = payload.pop("extra_image_ids", serializers.empty)
            payload.pop("image_url", None)
            payload.pop("extra_image_urls", None)
            payload["line_no"] = payload.get("line_no") or idx
            payload["quantity"] = toDecimal(payload.get("quantity"))
            payload["spare_quantity"] = toDecimal(payload.get("spare_quantity"))
            payload["description"] = (payload.get("description") or "")[:300]
            payload["model_no"] = (payload.get("model_no") or "")[:200]
            payload["note_link"] = (payload.get("note_link") or "")[:500]
            payload["hs_code"] = (payload.get("hs_code") or "")[:50]
            payload["picture_text"] = (payload.get("picture_text") or "")[:500]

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
            if extra_image_ids is not serializers.empty:
                self._syncExtraImages(item, extra_image_ids, ordersheet)
        ordersheet.items.exclude(id__in=keep_ids).delete()
        self._gcOrphanImages(ordersheet)

    def _applyDefaults(self, validated_data, order):
        if not validated_data.get("customer_display"):
            validated_data["customer_display"] = defaultCustomerName(order)
        if not validated_data.get("end_customer_display"):
            validated_data["end_customer_display"] = defaultEndCustomerName(order)
        if not validated_data.get("order_date"):
            created = getattr(order, "created_at", None)
            validated_data["order_date"] = (
                timezone.localtime(created).date()
                if created
                else timezone.localdate()
            )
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
        elif (self.context.get("prefill_source") or "proforma") == "proforma":
            from apps.ordersheets.prefill import (
                latestProformaFor,
                ordersheetItemsFromProforma,
            )

            source = latestProformaFor(order)
            if source is not None:
                for payload in ordersheetItemsFromProforma(source, ordersheet):
                    OrdersheetItem.objects.create(ordersheet=ordersheet, **payload)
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
