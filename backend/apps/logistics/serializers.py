from decimal import Decimal

from django.db import transaction
from rest_framework import serializers

from apps.logistics.freight import deriveItemFields
from apps.logistics.models import CompanyProfile, FreightRate, Shipment, ShipmentItem


class CompanyProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = CompanyProfile
        fields = ("id", "name", "address", "contact", "phone", "updated_at")
        read_only_fields = ("id", "updated_at")


class FreightRateSerializer(serializers.ModelSerializer):
    class Meta:
        model = FreightRate
        fields = (
            "id",
            "transport_mode",
            "payment_type",
            "weight_from",
            "weight_to",
            "amount",
            "currency",
        )

    def validate(self, attrs):
        instance = self.instance
        mode = attrs.get("transport_mode", getattr(instance, "transport_mode", FreightRate.TransportMode.AIR))
        payment = attrs.get("payment_type", getattr(instance, "payment_type", None))
        weight_from = attrs.get("weight_from", getattr(instance, "weight_from", None))
        weight_to = attrs.get("weight_to", getattr(instance, "weight_to", None))
        if weight_from is not None and weight_to is not None:
            if weight_from < 0 or weight_to <= weight_from:
                raise serializers.ValidationError({"weight_to": "重量上限必须大于下限"})
            overlapping = FreightRate.objects.filter(
                transport_mode=mode,
                payment_type=payment,
                weight_from__lt=weight_to,
                weight_to__gt=weight_from,
            )
            if instance is not None:
                overlapping = overlapping.exclude(pk=instance.pk)
            if overlapping.exists():
                raise serializers.ValidationError({"weight_from": "重量区间与已有运费档位重叠"})
        return attrs


def fileUrl(file_field, request):
    if not file_field:
        return ""
    try:
        url = file_field.url
    except Exception:
        return ""
    if request is None:
        return url
    try:
        return request.build_absolute_uri(url)
    except Exception:
        return url


def photoFileUrl(photo, request):
    if photo is None or not getattr(photo, "file", None):
        return ""
    return fileUrl(photo.file, request)


class ShipmentItemSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(required=False, allow_null=True)
    product_photo_url = serializers.SerializerMethodField()
    inbox_photo_url = serializers.SerializerMethodField()

    class Meta:
        model = ShipmentItem
        fields = (
            "id",
            "line_no",
            "shipping_mark",
            "pallet_no",
            "description",
            "name_cn",
            "material",
            "brand",
            "art_no",
            "quantity",
            "qty_per_carton",
            "cartons",
            "gross_per_carton",
            "gross_weight",
            "net_per_carton",
            "net_weight",
            "length_cm",
            "width_cm",
            "height_cm",
            "cbm_per_carton",
            "cbm",
            "hs_code",
            "product_use",
            "product_photo",
            "product_photo_url",
            "inbox_photo",
            "inbox_photo_url",
            "unit_price",
            "amount",
        )
        read_only_fields = ("product_photo_url", "inbox_photo_url")

    def get_product_photo_url(self, obj):
        return photoFileUrl(obj.product_photo, self.context.get("request"))

    def get_inbox_photo_url(self, obj):
        return photoFileUrl(obj.inbox_photo, self.context.get("request"))

    def validate(self, attrs):
        return deriveItemFields(attrs)


class ShipmentSerializer(serializers.ModelSerializer):
    items = ShipmentItemSerializer(many=True, required=False)
    order_no = serializers.CharField(source="order.order_no", read_only=True)
    pre_pack_photo_url = serializers.SerializerMethodField()
    small_pack_photo_url = serializers.SerializerMethodField()
    large_pack_photo_url = serializers.SerializerMethodField()

    class Meta:
        model = Shipment
        fields = (
            "id",
            "order",
            "order_no",
            "transport_mode",
            "payment_type",
            "invoice_no",
            "invoice_date",
            "payment_terms",
            "delivery_terms",
            "port_of_loading",
            "final_destination",
            "carrier",
            "vessel",
            "on_board_date",
            "bl_no",
            "lc_no",
            "remarks",
            "other_references",
            "customer",
            "end_customer",
            "consignee_name",
            "consignee_address",
            "consignee_address_ko",
            "consignee_contact",
            "consignee_phone",
            "consignee_fax",
            "consignee_postal_code",
            "actual_weight",
            "volume_weight",
            "chargeable_weight",
            "freight_amount",
            "freight_currency",
            "freight_basis",
            "pre_pack_photo",
            "pre_pack_photo_url",
            "small_pack_photo",
            "small_pack_photo_url",
            "large_pack_photo",
            "large_pack_photo_url",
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
            "actual_weight",
            "volume_weight",
            "chargeable_weight",
            "freight_amount",
            "freight_currency",
            "freight_basis",
            "generation_status",
            "generation_error",
            "pre_pack_photo_url",
            "small_pack_photo_url",
            "large_pack_photo_url",
            "created_at",
            "updated_at",
        )

    def get_pre_pack_photo_url(self, obj):
        return photoFileUrl(obj.pre_pack_photo, self.context.get("request"))

    def get_small_pack_photo_url(self, obj):
        return photoFileUrl(obj.small_pack_photo, self.context.get("request"))

    def get_large_pack_photo_url(self, obj):
        return photoFileUrl(obj.large_pack_photo, self.context.get("request"))

    def _rejectForeignPhoto(self, photo, field):
        if photo is None:
            return
        if self.instance is None or photo.shipment_id != self.instance.id:
            raise serializers.ValidationError({field: "照片不属于这张出货单"})

    def validate(self, attrs):
        customer = attrs.get("customer")
        end_customer = attrs.get("end_customer")
        if self.instance:
            if customer is None:
                customer = self.instance.customer
            if end_customer is None and "end_customer" not in attrs:
                end_customer = self.instance.end_customer
        if end_customer and customer and end_customer.customer_id != customer.id:
            raise serializers.ValidationError(
                {"end_customer": "最终客户必须属于所选下单客户"}
            )
        for field in ("pre_pack_photo", "small_pack_photo", "large_pack_photo"):
            if field in attrs:
                self._rejectForeignPhoto(attrs.get(field), field)
        for item in attrs.get("items") or []:
            for field in ("product_photo", "inbox_photo"):
                photo = item.get(field)
                if photo is not None and (
                    self.instance is None or photo.shipment_id != self.instance.id
                ):
                    raise serializers.ValidationError({"items": "照片不属于这张出货单"})
        return attrs

    def _syncItems(self, shipment, items):
        keep_ids = []
        for idx, raw in enumerate(items, start=1):
            payload = deriveItemFields(dict(raw))
            item_id = payload.pop("id", None)
            payload["line_no"] = payload.get("line_no") or idx
            if item_id:
                try:
                    item = shipment.items.get(pk=item_id)
                except ShipmentItem.DoesNotExist as exc:
                    raise serializers.ValidationError(
                        {"items": f"明细不存在: {item_id}"}
                    ) from exc
                for key, value in payload.items():
                    setattr(item, key, value)
                item.save()
                keep_ids.append(item.id)
            else:
                item = ShipmentItem.objects.create(shipment=shipment, **payload)
                keep_ids.append(item.id)
        shipment.items.exclude(id__in=keep_ids).delete()

    def _applyConsigneeDefaults(self, shipment, validated):
        order = shipment.order
        if "customer" not in validated and shipment.customer_id is None and order.customer_id:
            shipment.customer = order.customer
        if (
            "end_customer" not in validated
            and shipment.end_customer_id is None
            and getattr(order, "end_customer_id", None)
        ):
            shipment.end_customer = order.end_customer

        source = shipment.end_customer or shipment.customer
        if source and not (validated.get("consignee_name") or shipment.consignee_name):
            shipment.consignee_name = getattr(source, "consignee_name", None) or source.name
            address_en = (getattr(source, "address_en", "") or "").strip()
            address_ko = (getattr(source, "address_ko", "") or "").strip()
            legacy_address = (getattr(source, "address", "") or "").strip()
            shipment.consignee_address = address_en or legacy_address
            shipment.consignee_address_ko = address_ko
            shipment.consignee_postal_code = getattr(source, "postal_code", "") or ""
            shipment.consignee_phone = getattr(source, "phone", "") or ""
            shipment.consignee_contact = getattr(source, "contact", "") or ""

    @transaction.atomic
    def create(self, validated_data):
        items = validated_data.pop("items", [])
        order = self.context["order"]
        user = self.context.get("request").user if self.context.get("request") else None
        shipment = Shipment(order=order, created_by=user, **validated_data)
        self._applyConsigneeDefaults(shipment, validated_data)
        shipment.save()
        kind = self.context.get("prefill_source")
        if kind:
            from apps.ordersheets.prefill import (
                shipmentItemsFromOrdersheet,
                shipmentItemsFromProforma,
                sourceDocument,
            )

            source = sourceDocument(order, kind)
            if source is not None:
                build = (
                    shipmentItemsFromProforma
                    if kind == "proforma"
                    else shipmentItemsFromOrdersheet
                )
                for payload in build(source, shipment):
                    ShipmentItem.objects.create(shipment=shipment, **payload)
                return shipment
        if items:
            self._syncItems(shipment, items)
        return shipment

    @transaction.atomic
    def update(self, instance, validated_data):
        items = validated_data.pop("items", serializers.empty)
        for key, value in validated_data.items():
            setattr(instance, key, value)
        self._applyConsigneeDefaults(instance, validated_data)
        instance.save()
        if items is not serializers.empty:
            self._syncItems(instance, items)
        return instance


class FreightCalcInputSerializer(serializers.Serializer):
    # Accept finer input (e.g. summed gross_weight with 3dp) then quantize to 2dp.
    actual_weight = serializers.DecimalField(max_digits=12, decimal_places=6)
    length_cm = serializers.DecimalField(max_digits=10, decimal_places=6)
    width_cm = serializers.DecimalField(max_digits=10, decimal_places=6)
    height_cm = serializers.DecimalField(max_digits=10, decimal_places=6)
    cartons = serializers.DecimalField(max_digits=12, decimal_places=6)
    payment_type = serializers.ChoiceField(
        choices=Shipment.PaymentType.choices, required=False
    )

    def validate(self, attrs):
        from decimal import Decimal, ROUND_HALF_UP

        twop = Decimal("0.01")
        for key in ("actual_weight", "length_cm", "width_cm", "height_cm", "cartons"):
            if key in attrs and attrs[key] is not None:
                attrs[key] = Decimal(attrs[key]).quantize(twop, rounding=ROUND_HALF_UP)
        return attrs
