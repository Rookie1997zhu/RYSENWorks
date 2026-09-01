from django.db import transaction
from django.db.models.deletion import ProtectedError
from rest_framework import serializers

from apps.catalog.models import Customer, EndCustomer, Product


class EndCustomerSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(required=False, allow_null=True)

    class Meta:
        model = EndCustomer
        fields = (
            "id",
            "name",
            "address",
            "postal_code",
            "phone",
            "created_at",
        )
        read_only_fields = ("created_at",)

    def validate_name(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("最终客户公司名称必填")
        return value

    def validate_address(self, value):
        return (value or "").strip()

    def validate_postal_code(self, value):
        return (value or "").strip()

    def validate_phone(self, value):
        return (value or "").strip()


def validateEndCustomerList(value):
    names = []
    for item in value or []:
        name = (item.get("name") or "").strip() if isinstance(item, dict) else getattr(item, "name", "")
        if not name:
            raise serializers.ValidationError("最终客户公司名称必填")
        key = name.casefold()
        if key in names:
            raise serializers.ValidationError(f"最终客户公司名称重复：{name}")
        names.append(key)
    return value


def syncEndCustomers(customer, items):
    items = items if items is not None else []
    existing = {ec.pk: ec for ec in customer.end_customers.all()}
    keep_ids = set()

    for item in items:
        payload = {
            "name": (item.get("name") or "").strip(),
            "address": (item.get("address") or "").strip(),
            "postal_code": (item.get("postal_code") or "").strip(),
            "phone": (item.get("phone") or "").strip(),
        }
        ec_id = item.get("id")
        if ec_id:
            ec = existing.get(ec_id)
            if ec is None:
                raise serializers.ValidationError(
                    {"end_customers": f"最终客户不存在或不属于该客户：{ec_id}"}
                )
            for key, val in payload.items():
                setattr(ec, key, val)
            ec.save(update_fields=["name", "address", "postal_code", "phone"])
            keep_ids.add(ec.pk)
        else:
            EndCustomer.objects.create(customer=customer, **payload)

    for ec_id, ec in existing.items():
        if ec_id not in keep_ids:
            try:
                ec.delete()
            except ProtectedError as exc:
                raise serializers.ValidationError(
                    {
                        "end_customers": f"最终客户「{ec.name}」仍有关联订单，无法删除",
                    }
                ) from exc


class CustomerSerializer(serializers.ModelSerializer):
    end_customers = EndCustomerSerializer(many=True, required=False)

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
            "end_customers",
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

    def validate_end_customers(self, value):
        return validateEndCustomerList(value)

    def _sync_end_customers(self, customer, items):
        syncEndCustomers(customer, items)

    @transaction.atomic
    def create(self, validated_data):
        end_customers = validated_data.pop("end_customers", [])
        customer = Customer.objects.create(**validated_data)
        self._sync_end_customers(customer, end_customers)
        return customer

    @transaction.atomic
    def update(self, instance, validated_data):
        end_customers = validated_data.pop("end_customers", serializers.empty)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if end_customers is not serializers.empty:
            self._sync_end_customers(instance, end_customers)
        return instance


class CustomerEndCustomersUpdateSerializer(serializers.Serializer):
    """客户角色仅可维护 end_customers，忽略其它主档字段。"""

    end_customers = EndCustomerSerializer(many=True)

    def validate_end_customers(self, value):
        return validateEndCustomerList(value)

    @transaction.atomic
    def update(self, instance, validated_data):
        syncEndCustomers(instance, validated_data.get("end_customers", []))
        return instance


class ProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = ("id", "code", "name", "unit", "created_at")
        read_only_fields = ("id", "created_at")
