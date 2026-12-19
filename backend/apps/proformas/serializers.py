from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from apps.catalog.models import Customer
from apps.common.oss_storage import scheduleStorageDeletesAfterCommit
from apps.inventory.models import StockItem
from apps.proformas.models import (
    ProformaImage,
    ProformaInvoice,
    ProformaInvoiceItem,
    ProformaItemImage,
)


def toDecimal(value, default="0") -> Decimal:
    if value is None or value == "":
        return Decimal(default)
    return Decimal(str(value))


def deriveLineMetrics(quantity, unit_price, real_price) -> dict:
    qty = toDecimal(quantity)
    price = toDecimal(unit_price)
    cost = toDecimal(real_price)
    total = (qty * price).quantize(Decimal("0.00001"), rounding=ROUND_HALF_UP)
    total_real = (qty * cost).quantize(Decimal("0.00001"), rounding=ROUND_HALF_UP)
    profit = (price - cost).quantize(Decimal("0.00001"), rounding=ROUND_HALF_UP)
    profit_total = (qty * profit).quantize(Decimal("0.00001"), rounding=ROUND_HALF_UP)
    percentage = None
    if cost != 0:
        percentage = (price / cost - Decimal("1")).quantize(
            Decimal("0.000001"), rounding=ROUND_HALF_UP
        )
    return {
        "quantity": qty,
        "unit_price": price,
        "real_price": cost,
        "total": total,
        "total_real": total_real,
        "profit": profit,
        "profit_total": profit_total,
        "percentage": percentage,
    }


def computeSummary(proforma: ProformaInvoice) -> dict:
    qty_sum = Decimal("0")
    total_sum = Decimal("0")
    total_real_sum = Decimal("0")
    profit_total_sum = Decimal("0")
    for item in proforma.items.all():
        metrics = deriveLineMetrics(item.quantity, item.unit_price, item.real_price)
        qty_sum += metrics["quantity"]
        total_sum += metrics["total"]
        total_real_sum += metrics["total_real"]
        profit_total_sum += metrics["profit_total"]
    percentage = None
    if total_sum != 0:
        percentage = (profit_total_sum / total_sum).quantize(
            Decimal("0.000001"), rounding=ROUND_HALF_UP
        )
    return {
        "quantity": str(qty_sum.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)),
        "total": str(total_sum.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        "total_real": str(total_real_sum.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        "profit_total": str(
            profit_total_sum.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        ),
        "percentage": str(percentage) if percentage is not None else None,
    }


def defaultPiNo(issue_date=None) -> str:
    d = issue_date or timezone.localdate()
    return f"RE-PI-{d.strftime('%y%m%d')}"


def snapshotFromCustomer(customer: Customer | None) -> dict:
    if customer is None:
        return {
            "customer_name": "",
            "customer_contact": "",
            "customer_phone": "",
            "customer_address": "",
        }
    name = (customer.name_en or "").strip() or (customer.name or "").strip()
    address = (customer.address_en or "").strip() or (customer.address or "").strip()
    return {
        "customer_name": name,
        "customer_contact": (customer.contact or "").strip(),
        "customer_phone": (customer.phone or "").strip(),
        "customer_address": address,
    }


def formatTelFax(phone: str, fax: str) -> str:
    phone = (phone or "").strip()
    fax = (fax or "").strip()
    parts = []
    if phone:
        parts.append(phone if phone.upper().startswith("TEL") else f"TEL : {phone}")
    if fax:
        parts.append(fax if fax.upper().startswith("FAX") else f"FAX : {fax}")
    return "  ".join(parts)


class ProformaInvoiceItemSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(required=False, allow_null=True)
    stock_item = serializers.PrimaryKeyRelatedField(
        queryset=StockItem.objects.filter(is_deleted=False),
        required=False,
        allow_null=True,
    )
    image_id = serializers.IntegerField(required=False, allow_null=True)
    stock_item_detail = serializers.SerializerMethodField()
    image_url = serializers.SerializerMethodField()
    extra_image_ids = serializers.ListField(
        child=serializers.IntegerField(), required=False, allow_empty=True
    )
    extra_image_urls = serializers.SerializerMethodField()
    total = serializers.SerializerMethodField()
    total_real = serializers.SerializerMethodField()
    profit = serializers.SerializerMethodField()
    profit_total = serializers.SerializerMethodField()
    percentage = serializers.SerializerMethodField()

    class Meta:
        model = ProformaInvoiceItem
        fields = (
            "id",
            "line_no",
            "source_line_no",
            "stock_item",
            "stock_item_detail",
            "image_id",
            "image_url",
            "extra_image_ids",
            "extra_image_urls",
            "model_name",
            "specification",
            "end_customer",
            "quantity",
            "unit_price",
            "real_price",
            "remark",
            "picture_text",
            "total",
            "total_real",
            "profit",
            "profit_total",
            "percentage",
        )
        read_only_fields = (
            "stock_item_detail",
            "image_url",
            "extra_image_urls",
            "total",
            "total_real",
            "profit",
            "profit_total",
            "percentage",
        )

    def _metrics(self, obj):
        return deriveLineMetrics(obj.quantity, obj.unit_price, obj.real_price)

    def get_total(self, obj):
        return str(self._metrics(obj)["total"])

    def get_total_real(self, obj):
        return str(self._metrics(obj)["total_real"])

    def get_profit(self, obj):
        return str(self._metrics(obj)["profit"])

    def get_profit_total(self, obj):
        return str(self._metrics(obj)["profit_total"])

    def get_percentage(self, obj):
        value = self._metrics(obj)["percentage"]
        return str(value) if value is not None else None

    def get_image_url(self, obj):
        request = self.context.get("request")
        file_field = None
        if obj.image_id and obj.image and obj.image.file:
            file_field = obj.image.file
        elif obj.stock_item_id and obj.stock_item and obj.stock_item.image:
            file_field = obj.stock_item.image
        if not file_field:
            return ""
        try:
            url = file_field.url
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

    def _stockImageUrl(self, stock):
        request = self.context.get("request")
        if not stock or not stock.image:
            return ""
        try:
            url = stock.image.url
        except Exception:
            return ""
        if request:
            return request.build_absolute_uri(url)
        return url

    def get_stock_item_detail(self, obj):
        if not obj.stock_item_id or not obj.stock_item:
            return None
        product = getattr(obj.stock_item, "product", None)
        return {
            "id": obj.stock_item_id,
            "code": getattr(product, "code", "") if product else "",
            "name": getattr(product, "name", "") if product else "",
            "model_no": obj.stock_item.model_no or "",
            "specification": obj.stock_item.specification or "",
            "image_url": self._stockImageUrl(obj.stock_item),
        }


class ProformaInvoiceSerializer(serializers.ModelSerializer):
    items = ProformaInvoiceItemSerializer(many=True, required=False)
    order_no = serializers.CharField(source="order.order_no", read_only=True)
    summary = serializers.SerializerMethodField()
    tel_fax = serializers.SerializerMethodField()

    class Meta:
        model = ProformaInvoice
        fields = (
            "id",
            "order",
            "order_no",
            "customer",
            "pi_no",
            "issue_date",
            "customer_name",
            "customer_contact",
            "customer_phone",
            "customer_fax",
            "customer_address",
            "tel_fax",
            "logistics_note",
            "offer_note",
            "payment_terms",
            "remark",
            "exchange_rate",
            "order_amount_krw",
            "freight_note",
            "freight_amount",
            "side_schedule_note",
            "side_owner_note",
            "side_payment_note",
            "side_shipping_note",
            "status",
            "generation_status",
            "generation_error",
            "items",
            "summary",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "order",
            "order_no",
            "generation_status",
            "generation_error",
            "summary",
            "tel_fax",
            "created_at",
            "updated_at",
        )

    def get_summary(self, obj):
        return computeSummary(obj)

    def get_tel_fax(self, obj):
        return formatTelFax(obj.customer_phone, obj.customer_fax)

    def validate_customer(self, value):
        return value

    def _resolveImage(self, proforma, image_id):
        if image_id is None:
            return None
        try:
            return ProformaImage.objects.get(pk=image_id, proforma=proforma)
        except ProformaImage.DoesNotExist as exc:
            raise serializers.ValidationError(
                {"image_id": f"图片不存在或不属于当前 PI: {image_id}"}
            ) from exc

    def _syncExtraImages(self, item, image_ids, proforma):
        item.extra_images.all().delete()
        for sort_order, image_id in enumerate(image_ids or [], start=1):
            image = self._resolveImage(proforma, image_id)
            if image is None:
                continue
            ProformaItemImage.objects.create(
                item=item, image=image, sort_order=sort_order
            )

    def _gcOrphanImages(self, proforma):
        used = set(
            proforma.items.exclude(image_id=None).values_list("image_id", flat=True)
        )
        used.update(
            ProformaItemImage.objects.filter(item__proforma=proforma).values_list(
                "image_id", flat=True
            )
        )
        orphans = list(proforma.images.exclude(id__in=used))
        names = [o.file.name for o in orphans if o.file]
        if orphans:
            ProformaImage.objects.filter(id__in=[o.id for o in orphans]).delete()
            scheduleStorageDeletesAfterCommit(names)

    def _syncItems(self, proforma, items):
        keep_ids = []
        for idx, raw in enumerate(items, start=1):
            payload = dict(raw)
            item_id = payload.pop("id", None)
            image_id = payload.pop("image_id", serializers.empty)
            extra_image_ids = payload.pop("extra_image_ids", serializers.empty)
            payload.pop("stock_item_detail", None)
            payload.pop("image_url", None)
            payload.pop("extra_image_urls", None)
            payload.pop("total", None)
            payload.pop("total_real", None)
            payload.pop("profit", None)
            payload.pop("profit_total", None)
            payload.pop("percentage", None)
            payload["line_no"] = payload.get("line_no") or idx
            payload["source_line_no"] = (payload.get("source_line_no") or "")[:32]
            payload["picture_text"] = (payload.get("picture_text") or "")[:500]

            stock_item = payload.get("stock_item")
            if isinstance(stock_item, int):
                try:
                    payload["stock_item"] = StockItem.objects.get(
                        pk=stock_item, is_deleted=False
                    )
                except StockItem.DoesNotExist as exc:
                    raise serializers.ValidationError(
                        {"stock_item": f"物料不存在: {stock_item}"}
                    ) from exc

            metrics = deriveLineMetrics(
                payload.get("quantity"),
                payload.get("unit_price"),
                payload.get("real_price"),
            )
            payload["quantity"] = metrics["quantity"]
            payload["unit_price"] = metrics["unit_price"]
            payload["real_price"] = metrics["real_price"]

            if item_id:
                try:
                    item = proforma.items.get(pk=item_id)
                except ProformaInvoiceItem.DoesNotExist as exc:
                    raise serializers.ValidationError(
                        {"items": f"明细不存在: {item_id}"}
                    ) from exc
                for key, value in payload.items():
                    setattr(item, key, value)
                if image_id is not serializers.empty:
                    item.image = self._resolveImage(proforma, image_id)
                item.save()
                keep_ids.append(item.id)
            else:
                image = None
                if image_id is not serializers.empty:
                    image = self._resolveImage(proforma, image_id)
                item = ProformaInvoiceItem.objects.create(
                    proforma=proforma, image=image, **payload
                )
                keep_ids.append(item.id)
            if extra_image_ids is not serializers.empty:
                self._syncExtraImages(item, extra_image_ids, proforma)
        proforma.items.exclude(id__in=keep_ids).delete()
        self._gcOrphanImages(proforma)

    def _applyCustomerSnapshot(self, validated_data, order, instance=None):
        customer = validated_data.get("customer", serializers.empty)
        if customer is serializers.empty:
            if instance is None:
                customer = order.customer
                validated_data["customer"] = customer
            else:
                return
        if customer is None and instance is None:
            customer = order.customer
            validated_data["customer"] = customer
        if customer is not None:
            # Only overwrite empty snapshot fields on create, or when customer changes
            snap = snapshotFromCustomer(customer)
            if instance is None or (
                "customer" in validated_data and customer != instance.customer
            ):
                for key, value in snap.items():
                    if key not in validated_data or validated_data.get(key) in (None, ""):
                        validated_data[key] = value
                    elif instance is not None and customer != instance.customer:
                        # customer switched: refresh snapshot fields unless explicitly provided
                        if key not in self.initial_data:
                            validated_data[key] = value

    @transaction.atomic
    def create(self, validated_data):
        items = validated_data.pop("items", [])
        order = self.context["order"]
        user = self.context.get("request").user if self.context.get("request") else None
        if not validated_data.get("issue_date"):
            validated_data["issue_date"] = timezone.localdate()
        if not validated_data.get("pi_no"):
            validated_data["pi_no"] = defaultPiNo(validated_data["issue_date"])
        if not validated_data.get("offer_note"):
            validated_data["offer_note"] = "We take the pleasure in offering you as follows :"
        if not validated_data.get("payment_terms"):
            validated_data["payment_terms"] = (
                "1. Payment Terms : TT in Advance "
                "(정식 발주 50% / 출고 전 50%, EX-Work)"
            )
        if not validated_data.get("logistics_note"):
            validated_data["logistics_note"] = "국제물류 / 송금방식 확인중…"
        self._applyCustomerSnapshot(validated_data, order)
        proforma = ProformaInvoice.objects.create(
            order=order, created_by=user, **validated_data
        )
        if items:
            self._syncItems(proforma, items)
        elif self.context.get("prefill_from_ordersheet"):
            from apps.ordersheets.prefill import (
                latestOrdersheetFor,
                proformaItemsFromOrdersheet,
            )

            source = latestOrdersheetFor(order)
            if source is not None:
                for payload in proformaItemsFromOrdersheet(source, proforma):
                    ProformaInvoiceItem.objects.create(proforma=proforma, **payload)
        return proforma

    @transaction.atomic
    def update(self, instance, validated_data):
        items = validated_data.pop("items", serializers.empty)
        self._applyCustomerSnapshot(validated_data, instance.order, instance)
        for key, value in validated_data.items():
            setattr(instance, key, value)
        instance.save()
        if items is not serializers.empty:
            self._syncItems(instance, items)
        return instance
