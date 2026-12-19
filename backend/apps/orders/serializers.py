from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from apps.catalog.serializers import (
    CustomerBriefSerializer,
    CustomerSerializer,
    EndCustomerBriefSerializer,
    EndCustomerSerializer,
    ProductSerializer,
)
from apps.common.html_sanitize import html_has_content, sanitize_html
from apps.common.permissions import isCustomerRole
from apps.common.permission_registry import userHasPermission
from apps.orders.cover_image import extractFirstImageSrc
from apps.orders.models import (
    Order,
    OrderDeliveryChange,
    OrderMilestone,
    OrderProductionReport,
    OrderQualityInspection,
    OrderStageTransition,
    PurchasePoExtract,
    PurchaseSamplePriceSheet,
    PurchasePoLine,
    StageAttachment,
    StageComment,
    StageFolder,
)
from apps.orders.rich_media_urls import normalizeRichMediaHtml, resignMediaSrc, resignRichMediaHtml
from apps.orders.services import recordStageTransition


def user_display_name(user):
    if not user:
        return ""
    name = (user.first_name or "").strip()
    return name or user.username


def validate_end_customer_belongs(end_customer, customer_id):
    if end_customer is None:
        return
    if end_customer.customer_id != customer_id:
        raise serializers.ValidationError({"end_customer": "最终客户必须属于所选下单客户"})


class StageAttachmentSerializer(serializers.ModelSerializer):
    uploaded_by_name = serializers.CharField(source="uploaded_by.username", read_only=True)
    reviewed_by_name = serializers.CharField(source="reviewed_by.username", read_only=True, default="")
    file_url = serializers.SerializerMethodField()
    preview_pdf_url = serializers.SerializerMethodField()
    folder_id = serializers.IntegerField(read_only=True, allow_null=True)

    class Meta:
        model = StageAttachment
        fields = (
            "id",
            "stage",
            "folder_id",
            "file",
            "file_url",
            "preview_pdf_url",
            "original_name",
            "file_size",
            "is_image",
            "display_zone",
            "conversion_status",
            "review_status",
            "reject_reason",
            "reviewed_by",
            "reviewed_by_name",
            "reviewed_at",
            "uploaded_by",
            "uploaded_by_name",
            "created_at",
        )
        read_only_fields = (
            "id",
            "folder_id",
            "file_url",
            "preview_pdf_url",
            "file_size",
            "is_image",
            "display_zone",
            "conversion_status",
            "review_status",
            "reject_reason",
            "reviewed_by",
            "reviewed_by_name",
            "reviewed_at",
            "uploaded_by",
            "uploaded_by_name",
            "created_at",
        )

    def get_file_url(self, obj):
        request = self.context.get("request")
        if not obj.file or not request or not request.user.is_authenticated:
            return ""
        from apps.orders.stage_media_urls import buildAttachmentSignedUrl

        return buildAttachmentSignedUrl(request, obj, "download")

    def get_preview_pdf_url(self, obj):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return ""
        # 列表默认不为图片/原生 PDF 再签 preview（前端用 file_url）；
        # 仅转换预览 PDF，或显式 include_preview_pdf_url 时签发。
        include_all = bool(self.context.get("include_preview_pdf_url"))
        has_converted_preview = bool(obj.preview_pdf)
        is_native_pdf = (obj.original_name or "").lower().endswith(".pdf")
        if not include_all and not has_converted_preview:
            return ""
        if not (has_converted_preview or is_native_pdf or obj.is_image):
            return ""
        from apps.orders.stage_media_urls import buildAttachmentSignedUrl

        return buildAttachmentSignedUrl(request, obj, "preview")


class StageCommentSerializer(serializers.ModelSerializer):
    author_name = serializers.SerializerMethodField()
    author_avatar_url = serializers.SerializerMethodField()
    parent_author_name = serializers.SerializerMethodField()
    parent = serializers.PrimaryKeyRelatedField(
        queryset=StageComment.objects.all(),
        required=False,
        allow_null=True,
    )
    mentioned_user_ids = serializers.ListField(
        child=serializers.IntegerField(),
        required=False,
        write_only=True,
        allow_empty=True,
    )
    mentioned_users = serializers.SerializerMethodField()

    class Meta:
        model = StageComment
        fields = (
            "id",
            "stage",
            "content",
            "author",
            "author_name",
            "author_avatar_url",
            "parent",
            "parent_author_name",
            "mentioned_user_ids",
            "mentioned_users",
            "created_at",
        )
        read_only_fields = (
            "id",
            "author",
            "author_name",
            "author_avatar_url",
            "parent_author_name",
            "mentioned_users",
            "created_at",
        )

    def to_internal_value(self, data):
        if hasattr(data, "copy"):
            data = data.copy()
        else:
            data = dict(data)
        if "parent_id" in data and "parent" not in data:
            data["parent"] = data.get("parent_id")
        return super().to_internal_value(data)

    def get_author_name(self, obj):
        return user_display_name(obj.author)

    def get_author_avatar_url(self, obj):
        from apps.accounts.serializers import avatarUrl

        return avatarUrl(obj.author, self.context.get("request"))

    def get_parent_author_name(self, obj):
        if not obj.parent_id:
            return ""
        parent = getattr(obj, "parent", None)
        if parent is None:
            return ""
        return user_display_name(parent.author)

    def get_mentioned_users(self, obj):
        users = obj.mentioned_users.all() if obj.pk else []
        return [
            {
                "id": u.id,
                "username": u.username,
                "display_name": user_display_name(u),
            }
            for u in users
        ]

    def validate_content(self, value):
        value = sanitize_html(value or "")
        value = normalizeRichMediaHtml(value)
        if not html_has_content(value):
            raise serializers.ValidationError("留言内容不能为空")
        return value

    def validate_mentioned_user_ids(self, value):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        ids = sorted({int(x) for x in (value or []) if x})
        if not ids:
            return []
        qs = User.objects.filter(pk__in=ids, is_active=True).exclude(role=User.Role.CUSTOMER)
        found = {u.pk: u for u in qs}
        missing = [i for i in ids if i not in found]
        if missing:
            raise serializers.ValidationError(f"不可提及的用户：{missing}")
        self._mentioned_user_objs = list(found.values())
        return ids

    def validate(self, attrs):
        parent = attrs.get("parent")
        if parent is None:
            return attrs
        order = self.context.get("order")
        if order is not None and parent.order_id != order.id:
            raise serializers.ValidationError({"parent": "只能回复同一订单下的留言"})
        if parent.parent_id is not None:
            raise serializers.ValidationError({"parent": "仅支持一层回复"})
        return attrs

    def create(self, validated_data):
        validated_data.pop("mentioned_user_ids", None)
        comment = super().create(validated_data)
        users = getattr(self, "_mentioned_user_objs", [])
        if users:
            comment.mentioned_users.set(users)
        return comment

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["parent_id"] = instance.parent_id
        data["content"] = resignRichMediaHtml(
            data.get("content") or "",
            self.context.get("request"),
        )
        return data


class OrderImageContentSerializer(serializers.Serializer):
    image_html = serializers.CharField(required=False, allow_blank=True)

    def validate_image_html(self, value):
        return normalizeRichMediaHtml(sanitize_html(value or ""))


class OrderListSerializer(serializers.ModelSerializer):
    # 列表只展示名称，客户档案与终端客户明细由详情接口或客户列表接口提供
    customer_detail = CustomerBriefSerializer(source="customer", read_only=True)
    end_customer_detail = EndCustomerBriefSerializer(source="end_customer", read_only=True)
    product_detail = ProductSerializer(source="product", read_only=True)
    created_by_name = serializers.SerializerMethodField()
    current_stage_label = serializers.CharField(source="get_current_stage_display", read_only=True)
    unread_count = serializers.SerializerMethodField()
    has_unread = serializers.SerializerMethodField()
    has_unread_mention = serializers.SerializerMethodField()
    has_unread_reply = serializers.SerializerMethodField()
    cover_image_url = serializers.SerializerMethodField()
    delivery_offset_days = serializers.SerializerMethodField()
    border_tone = serializers.SerializerMethodField()
    ordersheet_state = serializers.SerializerMethodField()
    pi_state = serializers.SerializerMethodField()
    bom_state = serializers.SerializerMethodField()
    shipment_state = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = (
            "id",
            "order_no",
            "name",
            "customer",
            "customer_seq",
            "customer_detail",
            "end_customer",
            "end_customer_detail",
            "requirement",
            "product",
            "product_detail",
            "quantity",
            "delivery_date",
            "start_date",
            "remark",
            "current_stage",
            "current_stage_label",
            "order_type",
            "sample_cost",
            "sample_shipping_fee",
            "sample_currency",
            "had_delivery_overdue",
            "delivery_offset_days",
            "border_tone",
            "created_by",
            "created_by_name",
            "created_at",
            "updated_at",
            "unread_count",
            "has_unread",
            "has_unread_mention",
            "has_unread_reply",
            "cover_image_url",
            "ordersheet_state",
            "pi_state",
            "bom_state",
            "shipment_state",
        )
        read_only_fields = fields

    def _documentState(self, obj, code, annotation):
        """单据状态 done / draft / missing；客户账号或没有查看权限时返回 None。"""
        request = self.context.get("request")
        user = getattr(request, "user", None) if request else None
        if not user or isCustomerRole(user):
            return None
        if user.role != "admin" and not userHasPermission(user, code):
            return None
        # 只有 OrderViewSet 的查询带标记，其它来源返回 None
        return getattr(obj, annotation, None)

    def get_ordersheet_state(self, obj):
        return self._documentState(obj, "ordersheet.view", "_ordersheet_state")

    def get_pi_state(self, obj):
        return self._documentState(obj, "pi.view", "_pi_state")

    def get_bom_state(self, obj):
        return self._documentState(obj, "bom.view", "_bom_state")

    def get_shipment_state(self, obj):
        return self._documentState(obj, "shipment.view", "_shipment_state")

    def _today(self):
        from django.utils import timezone

        return self.context.get("today") or timezone.localdate()

    def get_delivery_offset_days(self, obj):
        from apps.orders.attention import offsetDays

        return offsetDays(obj.delivery_date, self._today())

    def get_border_tone(self, obj):
        from apps.orders.attention import borderTone

        shipping_map = self.context.get("shipping_entered_by_order_id") or {}
        return borderTone(
            delivery_date=obj.delivery_date,
            today=self._today(),
            current_stage=obj.current_stage,
            had_delivery_overdue=bool(obj.had_delivery_overdue),
            shipping_entered_date=shipping_map.get(obj.id),
        )

    def get_created_by_name(self, obj):
        return user_display_name(obj.created_by)

    def get_unread_count(self, obj):
        if hasattr(obj, "_unread_count"):
            return int(obj._unread_count or 0)
        return 0

    def get_has_unread(self, obj):
        return self.get_unread_count(obj) > 0

    def get_has_unread_mention(self, obj):
        if hasattr(obj, "_has_unread_mention"):
            return bool(obj._has_unread_mention)
        return False

    def get_has_unread_reply(self, obj):
        if hasattr(obj, "_has_unread_reply"):
            return bool(obj._has_unread_reply)
        return False

    def get_cover_image_url(self, obj):
        thumb = (getattr(obj, "cover_thumb", "") or "").strip()
        if thumb:
            return resignMediaSrc(thumb, self.context.get("request"))
        src = extractFirstImageSrc(getattr(obj, "image_html", "") or "")
        return resignMediaSrc(src, self.context.get("request"))


class OrderDeliveryChangeSerializer(serializers.ModelSerializer):
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = OrderDeliveryChange
        fields = ("id", "from_date", "to_date", "reason", "actor_name", "created_at")
        read_only_fields = fields

    def get_actor_name(self, obj):
        return user_display_name(obj.actor)


class OrderSerializer(OrderListSerializer):
    # 详情需要完整客户档案：出货单据据此带出收货方与终端客户选项
    customer_detail = CustomerSerializer(source="customer", read_only=True)
    end_customer_detail = EndCustomerSerializer(source="end_customer", read_only=True)
    delivery_changes = serializers.SerializerMethodField()
    shortage_in_production = serializers.SerializerMethodField()

    class Meta(OrderListSerializer.Meta):
        fields = OrderListSerializer.Meta.fields + (
            "image_html",
            "delivery_changes",
            "shortage_in_production",
        )
        read_only_fields = OrderListSerializer.Meta.read_only_fields + (
            "image_html",
            "delivery_changes",
            "shortage_in_production",
        )

    def get_shortage_in_production(self, obj):
        from apps.orders.services import computeShortageInProduction

        return computeShortageInProduction(obj)

    def get_unread_count(self, obj):
        if hasattr(obj, "_unread_count"):
            return int(obj._unread_count or 0)
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return 0
        from apps.notifications.models import Notification

        return (
            Notification.objects.filter(order_id=obj.pk)
            .exclude(actor_id=request.user.id)
            .exclude(reads__user=request.user)
            .count()
        )

    def get_delivery_changes(self, obj):
        request = self.context.get("request")
        user = getattr(request, "user", None) if request else None
        if isCustomerRole(user):
            return []
        rows = obj.delivery_changes.select_related("actor").all()
        return OrderDeliveryChangeSerializer(rows, many=True).data

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["image_html"] = resignRichMediaHtml(
            getattr(instance, "image_html", "") or "",
            self.context.get("request"),
        )
        request = self.context.get("request")
        user = getattr(request, "user", None) if request else None
        if isCustomerRole(user):
            data.pop("delivery_changes", None)
        return data


class OrderWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Order
        fields = (
            "name",
            "delivery_date",
            "end_customer",
            "requirement",
            "sample_cost",
            "sample_shipping_fee",
            "sample_currency",
        )
        extra_kwargs = {
            "end_customer": {"required": False, "allow_null": True},
            "requirement": {"required": False, "allow_blank": True},
            "sample_cost": {"required": False, "allow_null": True},
            "sample_shipping_fee": {"required": False, "allow_null": True},
            "sample_currency": {"required": False, "allow_blank": True},
        }

    def validate_name(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("订单名必填")
        return value

    def validate_requirement(self, value):
        return (value or "").strip()

    def validate(self, attrs):
        attrs = super().validate(attrs)
        delivery_date = attrs.get("delivery_date")
        if delivery_date is None and self.instance is not None:
            delivery_date = self.instance.delivery_date
        if delivery_date is None:
            return attrs

        if self.instance is not None:
            start = self.instance.start_date or (
                self.instance.created_at.date() if self.instance.created_at else timezone.localdate()
            )
        else:
            start = timezone.localdate()

        if delivery_date < start:
            raise serializers.ValidationError({"delivery_date": "交货日期不能早于起始日期"})

        is_sample = bool(
            self.instance is not None and self.instance.order_type == Order.OrderType.SAMPLE
        )
        if is_sample:
            if "end_customer" in attrs:
                attrs["end_customer"] = None
            if "requirement" in attrs:
                attrs["requirement"] = ""
            if "sample_currency" in attrs:
                currency = (attrs.get("sample_currency") or "CNY").strip().upper() or "CNY"
                attrs["sample_currency"] = currency[:8]
        else:
            attrs.pop("sample_cost", None)
            attrs.pop("sample_shipping_fee", None)
            attrs.pop("sample_currency", None)
            if "end_customer" in attrs and self.instance is not None:
                customer_id = self.instance.customer_id
                validate_end_customer_belongs(attrs.get("end_customer"), customer_id)
        return attrs


class OrderCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Order
        fields = (
            "customer",
            "order_no",
            "name",
            "delivery_date",
            "end_customer",
            "requirement",
            "order_type",
            "sample_cost",
            "sample_shipping_fee",
            "sample_currency",
        )
        extra_kwargs = {
            "customer": {"required": True},
            "end_customer": {"required": False, "allow_null": True},
            "requirement": {"required": False, "allow_blank": True},
            "order_type": {"required": False},
            "sample_cost": {"required": False, "allow_null": True},
            "sample_shipping_fee": {"required": False, "allow_null": True},
            "sample_currency": {"required": False, "allow_blank": True},
        }

    def validate_order_no(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("订单编号必填")
        if len(value) > 32:
            raise serializers.ValidationError("订单编号不能超过 32 个字符")
        if Order.objects.filter(order_no=value).exists():
            raise serializers.ValidationError("订单编号已存在")
        return value

    def validate_name(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("订单名必填")
        return value

    def validate_requirement(self, value):
        return (value or "").strip()

    def validate_customer(self, value):
        if value is None:
            raise serializers.ValidationError("客户必选")
        return value

    def validate_order_type(self, value):
        value = (value or Order.OrderType.PRODUCTION).strip()
        allowed = {choice.value for choice in Order.OrderType}
        if value not in allowed:
            raise serializers.ValidationError("订单类型不正确")
        return value

    def validate(self, attrs):
        delivery_date = attrs.get("delivery_date")
        if delivery_date is not None:
            start = timezone.localdate()
            if delivery_date < start:
                raise serializers.ValidationError({"delivery_date": "交货日期不能早于起始日期"})
        customer = attrs.get("customer")
        order_type = attrs.get("order_type", Order.OrderType.PRODUCTION)
        if order_type == Order.OrderType.SAMPLE:
            from apps.orders.services import userCanSeeSampleOrders

            request = self.context.get("request")
            user = getattr(request, "user", None) if request is not None else None
            if not userCanSeeSampleOrders(user):
                raise serializers.ValidationError({"order_type": "无权创建样品单"})
            attrs["end_customer"] = None
            attrs["requirement"] = ""
            currency = (attrs.get("sample_currency") or "CNY").strip().upper() or "CNY"
            attrs["sample_currency"] = currency[:8]
        else:
            if customer is not None:
                validate_end_customer_belongs(attrs.get("end_customer"), customer.pk)
            # 生产单不写入样品费用字段
            attrs.pop("sample_cost", None)
            attrs.pop("sample_shipping_fee", None)
            attrs.pop("sample_currency", None)
        return attrs

    def create(self, validated_data):
        user = self.context["request"].user
        order_no = validated_data.pop("order_no")
        validated_data.setdefault("order_type", Order.OrderType.PRODUCTION)
        if validated_data.get("order_type") != Order.OrderType.SAMPLE:
            validated_data.pop("sample_cost", None)
            validated_data.pop("sample_shipping_fee", None)
            validated_data.pop("sample_currency", None)
        with transaction.atomic():
            order = Order.objects.create(
                created_by=user,
                current_stage=Order.Stage.ORDER,
                start_date=timezone.localdate(),
                order_no=order_no,
                **validated_data,
            )
            recordStageTransition(
                order=order,
                from_stage="",
                to_stage=order.current_stage,
                kind=OrderStageTransition.Kind.CREATE,
                actor=user,
            )
        return order


class OrderUpdateSerializer(OrderWriteSerializer):
    delivery_change_reason = serializers.CharField(
        required=False, allow_blank=True, write_only=True, max_length=200
    )

    class Meta(OrderWriteSerializer.Meta):
        fields = OrderWriteSerializer.Meta.fields + ("order_no", "delivery_change_reason")

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if "delivery_change_reason" in attrs:
            attrs["delivery_change_reason"] = (attrs.get("delivery_change_reason") or "").strip()
        return attrs

    def update(self, instance, validated_data):
        validated_data.pop("delivery_change_reason", None)
        return super().update(instance, validated_data)

    def validate_order_no(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("订单编号必填")
        if len(value) > 32:
            raise serializers.ValidationError("订单编号不能超过 32 个字符")
        qs = Order.objects.filter(order_no=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("订单编号已存在")
        return value


class OrderScheduleQuerySerializer(serializers.Serializer):
    from_date = serializers.DateField()
    to_date = serializers.DateField()

    def validate(self, attrs):
        if attrs["from_date"] > attrs["to_date"]:
            raise serializers.ValidationError({"to_date": "结束日期不能早于开始日期"})
        return attrs


class OrderAttentionQuerySerializer(serializers.Serializer):
    ahead = serializers.IntegerField(required=False, min_value=0, max_value=90)
    overdue = serializers.IntegerField(required=False, min_value=0, max_value=365)
    limit = serializers.IntegerField(required=False, min_value=0, max_value=200)


class PendingReviewQuerySerializer(serializers.Serializer):
    limit = serializers.IntegerField(required=False, min_value=0, max_value=200, default=50)


class OrderMilestoneSerializer(serializers.ModelSerializer):
    created_by_name = serializers.SerializerMethodField()
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)

    class Meta:
        model = OrderMilestone
        fields = (
            "id",
            "order",
            "kind",
            "kind_label",
            "date",
            "title",
            "quantity",
            "is_done",
            "done_at",
            "created_by",
            "created_by_name",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "order",
            "kind_label",
            "created_by",
            "created_by_name",
            "created_at",
            "updated_at",
        )

    def get_created_by_name(self, obj):
        return user_display_name(obj.created_by)


class OrderMilestoneWriteSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=OrderMilestone.Kind.choices, required=False)
    date = serializers.DateField(required=False)
    title = serializers.CharField(max_length=200, required=False, allow_blank=True)
    quantity = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    is_done = serializers.BooleanField(required=False)
    done_at = serializers.DateField(required=False, allow_null=True)

    def validate_title(self, value):
        return (value or "").strip()

    def validate(self, attrs):
        kind = attrs.get("kind", getattr(self.instance, "kind", None))
        if "title" in attrs:
            title = attrs.get("title") or ""
        else:
            title = (getattr(self.instance, "title", "") or "") if self.instance else ""
        if kind == OrderMilestone.Kind.OTHER and not title:
            raise serializers.ValidationError({"title": "类型为其他时必须填写说明"})
        return attrs


def computeInspectionDefectRate(kind, inspected_qty, defect_qty):
    del kind
    inspected = int(inspected_qty or 0)
    defect = int(defect_qty or 0)
    if inspected <= 0:
        return None
    return round(defect / inspected, 6)


class OrderProductionReportSerializer(serializers.ModelSerializer):
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = OrderProductionReport
        fields = (
            "id",
            "order",
            "work_date",
            "completed_qty",
            "remark",
            "created_by",
            "created_by_name",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_created_by_name(self, obj):
        return user_display_name(obj.created_by)


class OrderProductionReportWriteSerializer(serializers.Serializer):
    work_date = serializers.DateField(required=False)
    completed_qty = serializers.IntegerField(required=False, min_value=0)
    remark = serializers.CharField(required=False, allow_blank=True, max_length=2000)

    def to_internal_value(self, data):
        if hasattr(data, "__contains__") and "defect_qty" in data:
            raise serializers.ValidationError({"defect_qty": "产量不记录不良数量"})
        return super().to_internal_value(data)

    def validate_remark(self, value):
        return (value or "").strip()


class OrderQualityInspectionSerializer(serializers.ModelSerializer):
    created_by_name = serializers.SerializerMethodField()
    defect_rate = serializers.SerializerMethodField()

    class Meta:
        model = OrderQualityInspection
        fields = (
            "id",
            "order",
            "work_date",
            "kind",
            "part_name",
            "inspected_qty",
            "defect_qty",
            "defect_rate",
            "remark",
            "created_by",
            "created_by_name",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_created_by_name(self, obj):
        return user_display_name(obj.created_by)

    def get_defect_rate(self, obj):
        return computeInspectionDefectRate(obj.kind, obj.inspected_qty, obj.defect_qty)


class OrderQualityInspectionWriteSerializer(serializers.Serializer):
    work_date = serializers.DateField(required=False)
    kind = serializers.ChoiceField(choices=OrderQualityInspection.Kind.choices, required=False)
    part_name = serializers.CharField(required=False, allow_blank=True, max_length=200)
    inspected_qty = serializers.IntegerField(required=False, allow_null=True, min_value=0)
    defect_qty = serializers.IntegerField(required=False, min_value=0)
    remark = serializers.CharField(required=False, allow_blank=True, max_length=2000)

    def validate_remark(self, value):
        return (value or "").strip()

    def validate_part_name(self, value):
        return (value or "").strip()

    def validate(self, attrs):
        instance = self.instance
        kind = attrs.get("kind", getattr(instance, "kind", None) if instance else None)
        if not kind:
            raise serializers.ValidationError({"kind": "必填"})
        if instance is None and "work_date" not in attrs:
            raise serializers.ValidationError({"work_date": "必填"})

        part_name = attrs.get("part_name", getattr(instance, "part_name", "") if instance else "")
        part_name = (part_name or "").strip()
        defect = attrs.get("defect_qty", getattr(instance, "defect_qty", 0) if instance else 0)
        if defect is None:
            defect = 0
        if "inspected_qty" in attrs:
            inspected = attrs.get("inspected_qty")
        else:
            inspected = getattr(instance, "inspected_qty", None) if instance else None

        if kind == OrderQualityInspection.Kind.INCOMING:
            if not part_name:
                raise serializers.ValidationError({"part_name": "来料质检必须填写物料名称"})
            attrs["part_name"] = part_name
        else:
            if part_name:
                raise serializers.ValidationError({"part_name": "成品质检不填写物料名称"})
            attrs["part_name"] = ""
        qty_name = "总数量"
        if inspected is None:
            raise serializers.ValidationError({"inspected_qty": f"必须填写{qty_name}"})
        if defect > inspected:
            raise serializers.ValidationError({"defect_qty": f"不良数量不能大于{qty_name}"})
        if inspected == 0 and defect > 0:
            raise serializers.ValidationError({"defect_qty": f"{qty_name}为 0 时不能有不良数量"})
        attrs["inspected_qty"] = inspected
        attrs["defect_qty"] = defect
        return attrs


class OrderScheduleSerializer(serializers.ModelSerializer):
    start_date = serializers.SerializerMethodField()
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    milestones = OrderMilestoneSerializer(many=True, read_only=True)

    class Meta:
        model = Order
        fields = (
            "id",
            "order_no",
            "name",
            "customer_name",
            "start_date",
            "delivery_date",
            "current_stage",
            "milestones",
        )

    def get_start_date(self, obj):
        if obj.start_date:
            return obj.start_date
        if obj.created_at:
            return obj.created_at.date()
        return None


class AttachmentReviewSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["approve", "reject"])
    reject_reason = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        if attrs.get("action") == "reject" and not (attrs.get("reject_reason") or "").strip():
            raise serializers.ValidationError({"reject_reason": "不同意时必须填写理由"})
        return attrs


class StageFolderSerializer(serializers.ModelSerializer):
    parent_id = serializers.IntegerField(read_only=True, allow_null=True)
    created_by_name = serializers.CharField(source="created_by.username", read_only=True)

    class Meta:
        model = StageFolder
        fields = (
            "id",
            "stage",
            "name",
            "parent_id",
            "created_by",
            "created_by_name",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "stage",
            "parent_id",
            "created_by",
            "created_by_name",
            "created_at",
            "updated_at",
        )


class StageFolderWriteSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=100, required=False)
    parent_id = serializers.IntegerField(required=False, allow_null=True)

    def validate_name(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("文件夹名称不能为空")
        return value

    def validate(self, attrs):
        if "name" not in attrs and "parent_id" not in self.initial_data:
            raise serializers.ValidationError("请提供 name 或 parent_id")
        return attrs


class StageAttachmentMoveSerializer(serializers.Serializer):
    folder_id = serializers.IntegerField(required=True, allow_null=True)


class PurchasePoLineSerializer(serializers.ModelSerializer):
    class Meta:
        model = PurchasePoLine
        fields = (
            "id",
            "line_no",
            "product",
            "description",
            "attr_text",
            "supplier_pn",
            "unit",
            "quantity",
            "unit_price",
            "amount",
            "delivery_date",
        )


class PurchasePoExtractSerializer(serializers.ModelSerializer):
    lines = PurchasePoLineSerializer(many=True, read_only=True)
    source_file = serializers.CharField(source="attachment.original_name", read_only=True)

    class Meta:
        model = PurchasePoExtract
        fields = (
            "id",
            "attachment_id",
            "source_file",
            "file_sha256",
            "po_no",
            "supplier_name",
            "effective_date",
            "currency",
            "payment_term",
            "pr_no",
            "status",
            "error",
            "extracted_at",
            "created_at",
            "lines",
        )
        read_only_fields = fields


class PurchaseSamplePriceSheetSerializer(serializers.ModelSerializer):
    class Meta:
        model = PurchaseSamplePriceSheet
        fields = (
            "id",
            "image_html",
            "updated_at",
        )
        read_only_fields = ("id", "updated_at")

    def validate_image_html(self, value):
        return normalizeRichMediaHtml(sanitize_html(value or ""))

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        data["image_html"] = resignRichMediaHtml(
            data.get("image_html") or "", request
        )
        return data
