from rest_framework import serializers

from apps.catalog.models import Customer, Product


class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = (
            "id",
            "name",
            "address",
            "postal_code",
            "contact",
            "phone",
            "created_at",
        )
        read_only_fields = ("id", "created_at")
        # 由 validate_name 统一做 strip + 唯一性，避免未 strip 时误判
        extra_kwargs = {"name": {"validators": []}}

    def validate_name(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("公司名称必填")
        qs = Customer.objects.filter(name=value)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("该公司名称已存在")
        return value


class ProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = ("id", "code", "name", "unit", "created_at")
        read_only_fields = ("id", "created_at")
