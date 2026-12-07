from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO

from django.db import transaction
from rest_framework import serializers

from apps.boms.models import Bom, BomImage, BomItem, BomSmartImport
from apps.common.oss_storage import scheduleStorageDeletesAfterCommit
from apps.inventory.models import StockItem


def deriveAmount(quantity, unit_price) -> Decimal:
    qty = Decimal(quantity or 0)
    price = Decimal(unit_price or 0)
    return (qty * price).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)


def latestProformaFor(order):
    from apps.proformas.models import ProformaInvoice

    return (
        ProformaInvoice.objects.filter(order=order, items__isnull=False)
        .prefetch_related("items", "items__image")
        .distinct()
        .order_by("-id")
        .first()
    )


def bomProductRowsFromProforma(proforma, bom):
    """Create PRODUCT row payloads from PI items (name / qty / image only)."""
    from apps.ordersheets.prefill import copyImageFile

    rows = []
    for idx, src in enumerate(proforma.items.all(), start=1):
        image = copyImageFile(src.image, BomImage, bom=bom)
        rows.append(
            {
                "line_no": idx,
                "row_type": BomItem.RowType.PRODUCT,
                "seq_no": str(idx),
                "part_name": (src.model_name or "")[:200],
                "quantity": src.quantity or Decimal("0"),
                "unit_price": Decimal("0"),
                "amount": Decimal("0"),
                "image": image,
            }
        )
    return rows


def computeSummary(bom: Bom) -> dict:
    mc = sum((item.amount or Decimal("0")) for item in bom.items.all())
    mc = Decimal(mc).quantize(Decimal("0.00001"), rounding=ROUND_HALF_UP)
    sale = bom.sale_price
    unit_benefit = None
    margin_rate = None
    total_benefit = None
    mc_k = None
    sale_k = None
    benefit_k = None
    if sale is not None:
        unit_benefit = (Decimal(sale) - mc).quantize(
            Decimal("0.00001"), rounding=ROUND_HALF_UP
        )
        if Decimal(sale) != 0:
            margin_rate = (unit_benefit / Decimal(sale)).quantize(
                Decimal("0.0001"), rounding=ROUND_HALF_UP
            )
        if bom.plan_quantity is not None:
            total_benefit = (unit_benefit * Decimal(bom.plan_quantity)).quantize(
                Decimal("0.00001"), rounding=ROUND_HALF_UP
            )
    rate = bom.exchange_rate
    if rate is not None:
        rate = Decimal(rate)
        mc_k = (mc * rate).quantize(Decimal("0.00001"), rounding=ROUND_HALF_UP)
        if sale is not None:
            sale_k = (Decimal(sale) * rate).quantize(
                Decimal("0.00001"), rounding=ROUND_HALF_UP
            )
        if unit_benefit is not None:
            benefit_k = (unit_benefit * rate).quantize(
                Decimal("0.00001"), rounding=ROUND_HALF_UP
            )
    return {
        "mc": str(mc),
        "sale_price": str(sale) if sale is not None else None,
        "unit_benefit": str(unit_benefit) if unit_benefit is not None else None,
        "margin_rate": str(margin_rate) if margin_rate is not None else None,
        "total_benefit": str(total_benefit) if total_benefit is not None else None,
        "plan_quantity": bom.plan_quantity,
        "exchange_rate": str(rate) if rate is not None else None,
        "mc_k": str(mc_k) if mc_k is not None else None,
        "sale_price_k": str(sale_k) if sale_k is not None else None,
        "unit_benefit_k": str(benefit_k) if benefit_k is not None else None,
    }


class BomImageSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = BomImage
        fields = ("id", "url", "width", "height", "created_at")
        read_only_fields = fields

    def get_url(self, obj):
        request = self.context.get("request")
        if not obj.file:
            return ""
        try:
            url = obj.file.url
        except Exception:
            return ""
        if request:
            return request.build_absolute_uri(url)
        return url


class BomItemSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(required=False, allow_null=True)
    image_id = serializers.IntegerField(required=False, allow_null=True)
    image_url = serializers.SerializerMethodField()
    stock_item_detail = serializers.SerializerMethodField()

    class Meta:
        model = BomItem
        fields = (
            "id",
            "line_no",
            "row_type",
            "seq_no",
            "group_label",
            "level",
            "stock_item",
            "stock_item_detail",
            "image_id",
            "image_url",
            "part_name",
            "description",
            "material_note",
            "ref_no",
            "type1",
            "type_note",
            "official_vendor",
            "quantity",
            "quantity_formula",
            "unit_price",
            "unit_price_formula",
            "amount",
            "price_missing",
            "content_note",
            "vendor_name",
            "vendor_contact",
            "vendor_phone",
            "remark",
        )
        read_only_fields = ("amount", "image_url", "stock_item_detail")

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

    def get_stock_item_detail(self, obj):
        if not obj.stock_item_id or not obj.stock_item:
            return None
        product = getattr(obj.stock_item, "product", None)
        return {
            "id": obj.stock_item_id,
            "code": getattr(product, "code", "") if product else "",
            "name": getattr(product, "name", "") if product else "",
            "model_no": obj.stock_item.model_no or "",
            "supplier_name": obj.stock_item.supplier_name or "",
            "image_url": self._stockImageUrl(obj.stock_item),
        }

    def _stockImageUrl(self, stock):
        request = self.context.get("request")
        if not stock.image:
            return ""
        try:
            url = stock.image.url
        except Exception:
            return ""
        if request:
            return request.build_absolute_uri(url)
        return url


class BomSerializer(serializers.ModelSerializer):
    items = BomItemSerializer(many=True, required=False)
    order_no = serializers.CharField(source="order.order_no", read_only=True)
    summary = serializers.SerializerMethodField()

    class Meta:
        model = Bom
        fields = (
            "id",
            "order",
            "order_no",
            "title",
            "version",
            "doc_date",
            "author",
            "status",
            "plan_quantity",
            "sale_price",
            "exchange_rate",
            "generation_status",
            "generation_error",
            "remark",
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
            "created_at",
            "updated_at",
        )

    def get_summary(self, obj):
        return computeSummary(obj)

    def _resolveImage(self, bom, image_id):
        if image_id is None:
            return None
        try:
            return BomImage.objects.get(pk=image_id, bom=bom)
        except BomImage.DoesNotExist as exc:
            raise serializers.ValidationError(
                {"image_id": f"图片不存在或不属于当前 BOM: {image_id}"}
            ) from exc

    def _syncItems(self, bom, items):
        keep_ids = []
        for idx, raw in enumerate(items, start=1):
            payload = dict(raw)
            item_id = payload.pop("id", None)
            image_id = payload.pop("image_id", serializers.empty)
            payload.pop("image_url", None)
            payload.pop("stock_item_detail", None)
            payload.pop("amount", None)
            payload["line_no"] = payload.get("line_no") or idx
            quantity = payload.get("quantity", Decimal("0"))
            unit_price = payload.get("unit_price", Decimal("0"))
            row_type = payload.get("row_type") or BomItem.RowType.ITEM
            payload["row_type"] = row_type
            payload["group_label"] = (payload.get("group_label") or "")[:64]
            payload["type1"] = (payload.get("type1") or "")[:100]
            payload["type_note"] = (payload.get("type_note") or "")[:100]
            payload["official_vendor"] = (payload.get("official_vendor") or "")[:200]
            payload["quantity_formula"] = (payload.get("quantity_formula") or "")[:200]
            payload["unit_price_formula"] = (payload.get("unit_price_formula") or "")[:200]
            try:
                payload["level"] = int(payload.get("level") or 0)
            except (TypeError, ValueError):
                payload["level"] = 0
            price_missing = bool(payload.get("price_missing"))
            if row_type in (BomItem.RowType.GROUP, BomItem.RowType.PRODUCT):
                if row_type == BomItem.RowType.GROUP:
                    payload["quantity"] = Decimal("0")
                else:
                    payload["quantity"] = Decimal(str(quantity or 0))
                payload["unit_price"] = Decimal("0")
                payload["amount"] = Decimal("0")
                payload["price_missing"] = False
            elif price_missing:
                payload["price_missing"] = True
                payload["unit_price"] = Decimal("0")
                payload["amount"] = Decimal("0")
            else:
                payload["price_missing"] = False
                payload["amount"] = deriveAmount(quantity, unit_price)

            stock_item = payload.get("stock_item")
            if isinstance(stock_item, int):
                try:
                    payload["stock_item"] = StockItem.objects.get(pk=stock_item)
                except StockItem.DoesNotExist as exc:
                    raise serializers.ValidationError(
                        {"stock_item": f"物料不存在: {stock_item}"}
                    ) from exc

            if item_id:
                try:
                    item = bom.items.get(pk=item_id)
                except BomItem.DoesNotExist as exc:
                    raise serializers.ValidationError(
                        {"items": f"明细不存在: {item_id}"}
                    ) from exc
                for key, value in payload.items():
                    setattr(item, key, value)
                if image_id is not serializers.empty:
                    item.image = self._resolveImage(bom, image_id)
                item.save()
                keep_ids.append(item.id)
            else:
                image = None
                if image_id is not serializers.empty:
                    image = self._resolveImage(bom, image_id)
                item = BomItem.objects.create(bom=bom, image=image, **payload)
                keep_ids.append(item.id)
        bom.items.exclude(id__in=keep_ids).delete()
        self._gcOrphanImages(bom)

    def _gcOrphanImages(self, bom):
        used = set(
            bom.items.exclude(image_id=None).values_list("image_id", flat=True)
        )
        orphans = list(bom.images.exclude(id__in=used))
        names = [o.file.name for o in orphans if o.file]
        if orphans:
            BomImage.objects.filter(id__in=[o.id for o in orphans]).delete()
            scheduleStorageDeletesAfterCommit(names)

    @transaction.atomic
    def create(self, validated_data):
        items = validated_data.pop("items", [])
        order = self.context["order"]
        user = self.context.get("request").user if self.context.get("request") else None
        if not validated_data.get("title"):
            validated_data["title"] = (
                f"{order.order_no} {(order.name or '').strip()} Part List".strip()
            )
        bom = Bom.objects.create(order=order, created_by=user, **validated_data)
        if items:
            self._syncItems(bom, items)
        elif self.context.get("prefill_from_proforma", True):
            source = latestProformaFor(order)
            if source is not None:
                for payload in bomProductRowsFromProforma(source, bom):
                    BomItem.objects.create(bom=bom, **payload)
        return bom

    @transaction.atomic
    def update(self, instance, validated_data):
        items = validated_data.pop("items", serializers.empty)
        for key, value in validated_data.items():
            setattr(instance, key, value)
        instance.save()
        if items is not serializers.empty:
            self._syncItems(instance, items)
        return instance


class BomSmartImportSerializer(serializers.ModelSerializer):
    preview = serializers.SerializerMethodField()
    result_bom_id = serializers.IntegerField(read_only=True, allow_null=True)

    class Meta:
        model = BomSmartImport
        fields = (
            "id",
            "order",
            "original_name",
            "file_sha256",
            "source_kind",
            "status",
            "error",
            "preview",
            "warnings",
            "result_bom_id",
            "gemini_calls",
            "created_at",
            "updated_at",
            "extracted_at",
            "confirmed_at",
        )
        read_only_fields = fields

    def get_preview(self, obj):
        from apps.boms.smart_import_service import publicPreview

        return publicPreview(obj.preview)


def compressUploadedImage(uploaded_file, max_side: int = 1200, jpeg_quality: int = 85):
    """Return (content_bytes, content_type, width, height, filename_ext)."""
    from PIL import Image

    uploaded_file.seek(0)
    img = Image.open(uploaded_file)
    img.load()
    fmt = (img.format or "JPEG").upper()
    if fmt == "JPG":
        fmt = "JPEG"
    width, height = img.size
    longest = max(width, height)
    if longest > max_side:
        scale = max_side / float(longest)
        new_size = (max(1, int(width * scale)), max(1, int(height * scale)))
        img = img.resize(new_size, Image.Resampling.LANCZOS)
        width, height = img.size

    buf = BytesIO()
    save_kwargs = {}
    if fmt == "PNG":
        if img.mode not in ("RGB", "RGBA", "L", "LA", "P"):
            img = img.convert("RGBA")
        img.save(buf, format="PNG", optimize=True)
        content_type = "image/png"
        ext = ".png"
    else:
        if img.mode in ("RGBA", "LA", "P"):
            background = Image.new("RGB", img.size, (255, 255, 255))
            if img.mode == "P":
                img = img.convert("RGBA")
            background.paste(img, mask=img.split()[-1] if img.mode in ("RGBA", "LA") else None)
            img = background
        elif img.mode != "RGB":
            img = img.convert("RGB")
        img.save(buf, format="JPEG", quality=jpeg_quality, optimize=True)
        content_type = "image/jpeg"
        ext = ".jpg"
    return buf.getvalue(), content_type, width, height, ext
