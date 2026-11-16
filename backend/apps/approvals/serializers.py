from decimal import Decimal

from rest_framework import serializers

from apps.approvals.models import ApprovalAttachment, ApprovalRequest

MONEY = Decimal("0.01")


def money(value: Decimal) -> str:
    return str(Decimal(value).quantize(MONEY))


class LineItemSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200)
    quantity = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0.01"))
    unit_price = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0"))
    remark = serializers.CharField(required=False, allow_blank=True, max_length=200, default="")

    def validate(self, attrs):
        amount = (attrs["quantity"] * attrs["unit_price"]).quantize(MONEY)
        attrs["amount"] = money(amount)
        attrs["quantity"] = money(attrs["quantity"])
        attrs["unit_price"] = money(attrs["unit_price"])
        return attrs


def _lines(items):
    serializer = LineItemSerializer(data=items, many=True)
    serializer.is_valid(raise_exception=True)
    if not serializer.validated_data:
        raise serializers.ValidationError("至少填写一行明细")
    if len(serializer.validated_data) > 50:
        raise serializers.ValidationError("明细最多 50 行")
    total = sum((Decimal(row["amount"]) for row in serializer.validated_data), Decimal("0"))
    return list(serializer.validated_data), total.quantize(MONEY)


class ApprovalWriteSerializer(serializers.Serializer):
    form_type = serializers.ChoiceField(choices=ApprovalRequest.FormType.choices)
    title = serializers.CharField(required=False, allow_blank=True, max_length=200, default="")
    content = serializers.DictField()
    start_date = serializers.DateField(required=False, allow_null=True)
    end_date = serializers.DateField(required=False, allow_null=True)
    start_half = serializers.ChoiceField(
        choices=ApprovalRequest.Half.choices, required=False, default=ApprovalRequest.Half.AM
    )
    end_half = serializers.ChoiceField(
        choices=ApprovalRequest.Half.choices, required=False, default=ApprovalRequest.Half.PM
    )

    def validate(self, attrs):
        form_type = attrs["form_type"]
        content = attrs.get("content") or {}
        title = (attrs.get("title") or "").strip()
        if form_type == ApprovalRequest.FormType.LEAVE:
            attrs["content"] = self._leaveContent(content)
            attrs["title"] = title or "休假申请书"
            self._requireDates(attrs)
        elif form_type == ApprovalRequest.FormType.SICK_LEAVE:
            attrs["content"] = self._sickContent(content)
            attrs["title"] = title or "病假申请书"
            self._requireDates(attrs)
        elif form_type == ApprovalRequest.FormType.INCIDENT:
            normalized, loss = self._incidentContent(content)
            attrs["content"] = normalized
            if not title:
                raise serializers.ValidationError({"title": "请填写标题"})
            attrs["title"] = title
            attrs["amount"] = loss
        elif form_type == ApprovalRequest.FormType.EXPENSE:
            normalized, total = self._expenseContent(content)
            attrs["content"] = normalized
            attrs["title"] = title or "费用支出审批单"
            attrs["amount"] = total
        elif form_type == ApprovalRequest.FormType.PROPOSAL:
            normalized, total = self._proposalContent(content)
            attrs["content"] = normalized
            if not title:
                raise serializers.ValidationError({"title": "请填写提案标题"})
            attrs["title"] = title
            attrs["amount"] = total
        elif form_type == ApprovalRequest.FormType.SUPPLY_PURCHASE:
            normalized, total = self._supplyPurchaseContent(content)
            attrs["content"] = normalized
            attrs["title"] = title or "内部采购申请"
            attrs["amount"] = total
        return attrs

    def _requireDates(self, attrs):
        if not attrs.get("start_date") or not attrs.get("end_date"):
            raise serializers.ValidationError({"start_date": "请填写起止日期"})

    def _text(self, content, key, label, required=True, max_length=4000):
        value = str(content.get(key) or "").strip()
        if required and not value:
            raise serializers.ValidationError({key: f"请填写{label}"})
        if len(value) > max_length:
            raise serializers.ValidationError({key: f"{label}过长"})
        return value

    def _leaveContent(self, content):
        category = content.get("leave_category")
        valid = {item.value for item in ApprovalRequest.LeaveCategory}
        if category not in valid:
            raise serializers.ValidationError({"leave_category": "请选择休假类别"})
        return {
            "leave_category": category,
            "reason": self._text(content, "reason", "事由", max_length=2000),
            "handover": self._text(content, "handover", "工作交接人", max_length=100),
            "emergency_phone": self._text(content, "emergency_phone", "紧急联系电话", max_length=30),
        }

    def _sickContent(self, content):
        return {
            "symptom": self._text(content, "symptom", "病情说明", max_length=2000),
            "hospital": self._text(content, "hospital", "就诊医院", required=False, max_length=200),
        }

    def _incidentContent(self, content):
        when = str(content.get("when") or "").strip()
        if not when:
            raise serializers.ValidationError({"when": "请填写发生时间"})
        loss_raw = content.get("loss_amount")
        loss = None
        if loss_raw not in (None, ""):
            try:
                loss = Decimal(str(loss_raw)).quantize(MONEY)
            except Exception as exc:
                raise serializers.ValidationError({"loss_amount": "金额格式不正确"}) from exc
            if loss < 0:
                raise serializers.ValidationError({"loss_amount": "金额不能为负"})
        return {
            "when": when[:40],
            "where": self._text(content, "where", "地点", max_length=200),
            "who": self._text(content, "who", "相关人员", max_length=200),
            "what": self._text(content, "what", "事件经过"),
            "why": self._text(content, "why", "原因分析"),
            "how": self._text(content, "how", "处理及改进措施"),
            "loss_amount": money(loss) if loss is not None else None,
        }, loss

    def _expenseContent(self, content):
        expense_date = str(content.get("expense_date") or "").strip()
        if not expense_date:
            raise serializers.ValidationError({"expense_date": "请填写支出日期"})
        categories = {"traffic", "meal", "office", "express", "entertainment", "other"}
        category = content.get("category")
        if category not in categories:
            raise serializers.ValidationError({"category": "请选择费用类别"})
        pay_methods = {"cash", "transfer", "other"}
        pay_method = content.get("pay_method")
        if pay_method not in pay_methods:
            raise serializers.ValidationError({"pay_method": "请选择支付方式"})
        try:
            items, total = _lines(content.get("items") or [])
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({"items": exc.detail}) from exc
        return {
            "expense_date": expense_date[:10],
            "category": category,
            "items": items,
            "amount": money(total),
            "pay_method": pay_method,
            "payee": self._text(content, "payee", "收款方", max_length=200),
            "reason": self._text(content, "reason", "事由", max_length=2000),
        }, total

    def _proposalContent(self, content):
        categories = {"project", "equipment", "expense", "other"}
        category = content.get("category")
        if category not in categories:
            raise serializers.ValidationError({"category": "请选择类别"})
        try:
            items, total = _lines(content.get("items") or [])
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({"items": exc.detail}) from exc
        execute_date = str(content.get("execute_date") or "").strip()
        return {
            "category": category,
            "background": self._text(content, "background", "背景"),
            "purpose": self._text(content, "purpose", "目的与原因"),
            "plan": self._text(content, "plan", "方案内容"),
            "items": items,
            "amount": money(total),
            "expected_effect": self._text(content, "expected_effect", "预期效果"),
            "risk": self._text(content, "risk", "风险与对策", required=False),
            "execute_date": execute_date[:10],
        }, total

    def _supplyPurchaseContent(self, content):
        need_by_date = str(content.get("need_by_date") or "").strip()
        if not need_by_date:
            raise serializers.ValidationError({"need_by_date": "请填写希望到货日"})
        categories = {"office", "cleaning", "consumable", "other"}
        category = content.get("category")
        if category not in categories:
            raise serializers.ValidationError({"category": "请选择采购类别"})
        try:
            items, total = _lines(content.get("items") or [])
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({"items": exc.detail}) from exc
        return {
            "need_by_date": need_by_date[:10],
            "category": category,
            "reason": self._text(content, "reason", "事由", max_length=2000),
            "items": items,
            "amount": money(total),
        }, total


class DecisionSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=["approve", "reject"])
    comment = serializers.CharField(required=False, allow_blank=True, max_length=500, default="")

    def validate(self, attrs):
        if attrs["decision"] == "reject" and not (attrs.get("comment") or "").strip():
            raise serializers.ValidationError({"comment": "驳回时必须填写意见"})
        attrs["comment"] = (attrs.get("comment") or "").strip()
        return attrs


class ApprovalUserSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    username = serializers.CharField()
    first_name = serializers.CharField()


class ApprovalAttachmentSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = ApprovalAttachment
        fields = ("id", "original_name", "url", "created_at")
        read_only_fields = fields

    def get_url(self, obj):
        if not obj.file:
            return ""
        try:
            return obj.file.url
        except Exception:
            return ""


class ApprovalSerializer(serializers.ModelSerializer):
    applicant = ApprovalUserSerializer(read_only=True)
    decided_by = ApprovalUserSerializer(read_only=True)
    attachments = serializers.SerializerMethodField()
    attachment_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = ApprovalRequest
        fields = (
            "id",
            "doc_no",
            "form_type",
            "status",
            "title",
            "content",
            "amount",
            "start_date",
            "end_date",
            "start_half",
            "end_half",
            "leave_category",
            "leave_days",
            "applicant",
            "decided_by",
            "decided_at",
            "decision_comment",
            "attachments",
            "attachment_count",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_attachments(self, obj):
        cache = getattr(obj, "_prefetched_objects_cache", {})
        rows = cache.get("attachments")
        if rows is None:
            return []
        return ApprovalAttachmentSerializer(rows, many=True).data


CALENDAR_MAX_DAYS = 400


class ApprovalCalendarQuerySerializer(serializers.Serializer):
    from_date = serializers.DateField()
    to_date = serializers.DateField()

    def validate(self, attrs):
        if attrs["from_date"] > attrs["to_date"]:
            raise serializers.ValidationError({"to_date": "结束日期不能早于开始日期"})
        span = (attrs["to_date"] - attrs["from_date"]).days + 1
        if span > CALENDAR_MAX_DAYS:
            raise serializers.ValidationError({"to_date": "查询区间不能超过 400 天"})
        return attrs
