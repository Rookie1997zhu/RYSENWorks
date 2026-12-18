from decimal import Decimal

from rest_framework import serializers

from apps.common.response import fail

from .models import (
    MONEY,
    Account,
    AccountingAttachment,
    AccountingSettings,
    Attendance,
    CashEntry,
    Employee,
    Expense,
    MonthlySales,
    Payment,
    Payout,
)
from .payouts import expensePaid, overLimit, wageDue, wagePaid

# 会计金额校验的专用错误码：前端按码取中韩文案（accounting.errors.*），说清为什么不能保存
PAID_OVER_AMOUNT = "ACCOUNTING_PAID_OVER_AMOUNT"
AMOUNT_BELOW_PAID = "ACCOUNTING_AMOUNT_BELOW_PAID"
WAGE_BELOW_PAID = "ACCOUNTING_WAGE_BELOW_PAID"
ACCOUNT_NOT_SET = "ACCOUNTING_ACCOUNT_NOT_SET"
BEFORE_START = "ACCOUNTING_BEFORE_START"
TRANSFER_LOCKED = "ACCOUNTING_TRANSFER_LOCKED"


class LedgerQuerySerializer(serializers.Serializer):
    year_from = serializers.IntegerField(min_value=2000, max_value=2100)
    year_to = serializers.IntegerField(min_value=2000, max_value=2100)
    customer = serializers.IntegerField(required=False, allow_null=True)


class LedgerUpdateSerializer(serializers.Serializer):
    amount_override = serializers.DecimalField(required=False, allow_null=True, min_value=0, **MONEY)
    cost_override = serializers.DecimalField(required=False, allow_null=True, min_value=0, **MONEY)
    shipped_on = serializers.DateField(required=False, allow_null=True)
    note = serializers.CharField(required=False, allow_blank=True, max_length=2000)


class PaymentSerializer(serializers.ModelSerializer):
    amount = serializers.DecimalField(min_value=Decimal("0.01"), **MONEY)
    paid_on = serializers.DateField()
    # 新建必填；改的时候不能清空。早先没有账户的收款可以照改其他字段，也可以补选账户
    account = serializers.ChoiceField(choices=Account.choices, required=False)

    class Meta:
        model = Payment
        fields = ("id", "paid_on", "amount", "remitter", "voucher_no", "account", "note")

    def validate(self, attrs):
        if self.instance is None and not attrs.get("account"):
            raise serializers.ValidationError({"account": "请选择收款账户"})
        return attrs


class LedgerExportSerializer(serializers.Serializer):
    year_from = serializers.IntegerField(min_value=2000, max_value=2100)
    year_to = serializers.IntegerField(min_value=2000, max_value=2100)
    order_ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=False, max_length=2000)
    lang = serializers.ChoiceField(choices=["zh", "ko"], default="zh")


class SettleSerializer(serializers.Serializer):
    order_ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=False, max_length=2000)
    settled = serializers.BooleanField()


class SalesSerializer(serializers.ModelSerializer):
    class Meta:
        model = MonthlySales
        fields = ("id", "note")


class ExpenseSerializer(serializers.ModelSerializer):
    year = serializers.IntegerField(min_value=2000, max_value=2100)
    month = serializers.IntegerField(min_value=1, max_value=12)
    amount = serializers.DecimalField(min_value=Decimal("0.01"), **MONEY)

    class Meta:
        model = Expense
        fields = ("id", "category", "year", "month", "description", "supplier", "settlement", "amount", "note")

    def validate(self, attrs):
        current = self.instance
        pick = lambda name: attrs[name] if name in attrs else getattr(current, name, "")  # noqa: E731
        if pick("category") == Expense.Category.GOODS:
            if not pick("settlement"):
                raise serializers.ValidationError({"settlement": "货款必须选择现结或月结"})
        elif pick("settlement"):
            raise serializers.ValidationError({"settlement": "只有货款可以选择结算方式"})
        if current is not None and "amount" in attrs and attrs["amount"] < expensePaid(current.pk):
            raise serializers.ValidationError({"amount": "金额不能小于已付金额"}, code=AMOUNT_BELOW_PAID)
        return attrs


class FirstPayoutSerializer(serializers.Serializer):
    paid_on = serializers.DateField()
    amount = serializers.DecimalField(min_value=Decimal("0.01"), **MONEY)
    account = serializers.ChoiceField(choices=Account.choices)
    note = serializers.CharField(required=False, allow_blank=True, max_length=200)


class PayoutSerializer(serializers.ModelSerializer):
    amount = serializers.DecimalField(min_value=Decimal("0.01"), **MONEY)
    account = serializers.ChoiceField(choices=Account.choices)

    class Meta:
        model = Payout
        fields = ("id", "expense", "wage_year", "wage_month", "paid_on", "amount", "account", "note")
        extra_kwargs = {
            "wage_year": {"min_value": 2000, "max_value": 2100},
            "wage_month": {"min_value": 1, "max_value": 12},
        }

    def validate(self, attrs):
        current = self.instance
        pick = lambda name: attrs[name] if name in attrs else getattr(current, name, None)  # noqa: E731
        expense, year, month = pick("expense"), pick("wage_year"), pick("wage_month")
        hasWage = year is not None and month is not None
        halfWage = (year is None) != (month is None)
        if halfWage or (expense is not None) == hasWage:
            raise serializers.ValidationError("付款记录必须对应一条费用，或一个工资月份（年和月）")
        if expense is not None and overLimit(
            expense.amount, expensePaid(expense.pk, current.pk if current else None), pick("amount")
        ):
            raise serializers.ValidationError({"amount": "已付金额不能大于应付金额"}, code=PAID_OVER_AMOUNT)
        if hasWage and overLimit(
            wageDue(year, month), wagePaid(year, month, current.pk if current else None), pick("amount")
        ):
            raise serializers.ValidationError({"amount": "已付金额不能大于应付金额"}, code=PAID_OVER_AMOUNT)
        return attrs


class CashflowQuerySerializer(serializers.Serializer):
    account = serializers.ChoiceField(choices=Account.choices)
    year = serializers.IntegerField(min_value=2000, max_value=2100)
    month = serializers.IntegerField(required=False, min_value=1, max_value=12)


class AccountingSettingsSerializer(serializers.ModelSerializer):
    opening_loan = serializers.DecimalField(min_value=0, **MONEY)

    class Meta:
        model = AccountingSettings
        fields = ("public_opening", "public_start", "private_opening", "private_start", "opening_loan")
        extra_kwargs = {
            "public_start": {"allow_null": True},
            "private_start": {"allow_null": True},
        }


class CashEntrySerializer(serializers.ModelSerializer):
    amount = serializers.DecimalField(min_value=Decimal("0.01"), **MONEY)
    direction = serializers.ChoiceField(choices=CashEntry.Direction.choices, required=False)

    class Meta:
        model = CashEntry
        fields = ("id", "account", "direction", "entry_on", "amount", "title", "payee", "kind", "note")

    def _checkStart(self, account, day, field):
        start = getattr(AccountingSettings.load(), f"{account}_start")
        if start is None:
            raise serializers.ValidationError({field: "该账户还没有设置起算日期"}, code=ACCOUNT_NOT_SET)
        if day < start:
            raise serializers.ValidationError({"entry_on": "日期不能早于该账户的起算日期"}, code=BEFORE_START)

    def validate(self, attrs):
        current = self.instance
        pick = lambda name: attrs[name] if name in attrs else getattr(current, name, None)  # noqa: E731
        kind = pick("kind") or CashEntry.Kind.OTHER
        if current is not None and kind == CashEntry.Kind.TRANSFER:
            raise serializers.ValidationError({"kind": "账户互转不能修改，请删除后重新录入"}, code=TRANSFER_LOCKED)
        forced = {CashEntry.Kind.LOAN_IN: "in", CashEntry.Kind.LOAN_OUT: "out"}.get(kind)
        direction = forced or pick("direction")
        if kind != CashEntry.Kind.TRANSFER and not direction:
            raise serializers.ValidationError({"direction": "请选择收入或支出"})
        if direction:
            attrs["direction"] = direction
        self._checkStart(pick("account"), pick("entry_on"), "account")
        return attrs


class CashEntryCreateSerializer(CashEntrySerializer):
    """新建多一个 to_account：账户互转时的转入账户。"""

    to_account = serializers.ChoiceField(choices=Account.choices, required=False)

    class Meta(CashEntrySerializer.Meta):
        fields = CashEntrySerializer.Meta.fields + ("to_account",)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if attrs.get("kind") == CashEntry.Kind.TRANSFER:
            target = attrs.get("to_account")
            if not target or target == attrs["account"]:
                raise serializers.ValidationError({"to_account": "互转必须选择另一个账户"})
            self._checkStart(target, attrs["entry_on"], "to_account")
        else:
            attrs.pop("to_account", None)
        return attrs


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


def _accountingError(errors):
    """errors 里第一条带会计专用错误码的 ErrorDetail；没有则为 None。"""
    values = errors.values() if isinstance(errors, dict) else errors if isinstance(errors, list) else [errors]
    for value in values:
        if isinstance(value, (dict, list)):
            found = _accountingError(value)
        else:
            code = getattr(value, "code", None)
            found = value if isinstance(code, str) and code.startswith("ACCOUNTING_") else None
        if found is not None:
            return found
    return None


def invalid(serializer, request):
    errors = serializer.errors
    found = _accountingError(errors)
    if found is not None:
        return fail(found.code, str(found), errors=errors, request=request)
    return fail("VALIDATION_ERROR", "校验失败", errors=errors, request=request)
