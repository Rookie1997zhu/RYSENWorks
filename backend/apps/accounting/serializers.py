from decimal import Decimal

from rest_framework import serializers

from apps.common.response import fail

from .models import (
    MONEY,
    AccountingAttachment,
    Attendance,
    Employee,
    Expense,
    MonthlySales,
    Payment,
)


class LedgerQuerySerializer(serializers.Serializer):
    year_from = serializers.IntegerField(min_value=2000, max_value=2100)
    year_to = serializers.IntegerField(min_value=2000, max_value=2100)
    customer = serializers.IntegerField(required=False, allow_null=True)


class LedgerUpdateSerializer(serializers.Serializer):
    amount_override = serializers.DecimalField(required=False, allow_null=True, min_value=0, **MONEY)
    shipped_on = serializers.DateField(required=False, allow_null=True)
    note = serializers.CharField(required=False, allow_blank=True, max_length=2000)


class PaymentSerializer(serializers.ModelSerializer):
    amount = serializers.DecimalField(min_value=Decimal("0.01"), **MONEY)
    paid_on = serializers.DateField()

    class Meta:
        model = Payment
        fields = ("id", "paid_on", "amount", "note")


class LedgerExportSerializer(serializers.Serializer):
    year_from = serializers.IntegerField(min_value=2000, max_value=2100)
    year_to = serializers.IntegerField(min_value=2000, max_value=2100)
    order_ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=False, max_length=2000)
    lang = serializers.ChoiceField(choices=["zh", "ko"], default="zh")


class SettleSerializer(serializers.Serializer):
    order_ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=False, max_length=2000)
    settled = serializers.BooleanField()


class SalesSerializer(serializers.ModelSerializer):
    sales_amount = serializers.DecimalField(min_value=0, **MONEY)
    sales_cost = serializers.DecimalField(min_value=0, **MONEY)

    class Meta:
        model = MonthlySales
        fields = ("id", "sales_amount", "sales_cost", "note")


class ExpenseSerializer(serializers.ModelSerializer):
    year = serializers.IntegerField(min_value=2000, max_value=2100)
    month = serializers.IntegerField(min_value=1, max_value=12)
    amount = serializers.DecimalField(min_value=Decimal("0.01"), **MONEY)

    class Meta:
        model = Expense
        fields = ("id", "category", "year", "month", "description", "amount")


class ExpenseQuerySerializer(serializers.Serializer):
    year = serializers.IntegerField(min_value=2000, max_value=2100)
    month = serializers.IntegerField(required=False, min_value=1, max_value=12)
    category = serializers.ChoiceField(required=False, choices=Expense.Category.choices)


class AttachmentOwnerSerializer(serializers.Serializer):
    owner_type = serializers.ChoiceField(choices=AccountingAttachment.Owner.choices)
    owner_id = serializers.IntegerField(min_value=1)


class AttachmentSerializer(serializers.ModelSerializer):
    """故意不返回文件地址：凭证只能走带登录的下载接口。"""

    class Meta:
        model = AccountingAttachment
        fields = ("id", "original_name", "size", "created_at")


class EmployeeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Employee
        fields = ("id", "name", "group", "active")


class PaySerializer(serializers.Serializer):
    amount = serializers.DecimalField(min_value=0, **MONEY)


class AttendanceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Attendance
        fields = ("id", "employee", "work_date", "clock_in", "clock_out", "break_minutes", "status")
        extra_kwargs = {"break_minutes": {"max_value": 1440}}


class SummaryQuerySerializer(serializers.Serializer):
    year = serializers.IntegerField(min_value=2000, max_value=2100)


def invalid(serializer, request):
    return fail("VALIDATION_ERROR", "校验失败", errors=serializer.errors, request=request)
