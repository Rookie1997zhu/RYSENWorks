from decimal import Decimal

from rest_framework import serializers

from apps.common.response import fail

from .models import MONEY, Payment, ShipmentRecord


class LedgerQuerySerializer(serializers.Serializer):
    year_from = serializers.IntegerField(min_value=2000, max_value=2100)
    year_to = serializers.IntegerField(min_value=2000, max_value=2100)
    customer = serializers.IntegerField(required=False, allow_null=True)


class LedgerUpdateSerializer(serializers.Serializer):
    amount_override = serializers.DecimalField(required=False, allow_null=True, min_value=0, **MONEY)
    note = serializers.CharField(required=False, allow_blank=True, max_length=2000)


class SettleSerializer(serializers.Serializer):
    order_ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=False, max_length=2000)
    settled = serializers.BooleanField()


class PaymentSerializer(serializers.ModelSerializer):
    amount = serializers.DecimalField(min_value=Decimal("0.01"), **MONEY)

    class Meta:
        model = Payment
        fields = ("id", "paid_on", "amount", "note")


class ShipmentSerializer(serializers.ModelSerializer):
    quantity = serializers.IntegerField(min_value=1, max_value=100_000_000)

    class Meta:
        model = ShipmentRecord
        fields = ("id", "shipped_on", "quantity")


def invalid(serializer, request):
    return fail("VALIDATION_ERROR", "校验失败", errors=serializer.errors, request=request)
