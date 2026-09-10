from django.db import transaction
from django.db.models.deletion import ProtectedError
from rest_framework import serializers

from apps.catalog.models import Customer, EndCustomer, Product


def _strip(value):
    return (value or "").strip()


def normalizeEndCustomerItem(item):
    """Normalize one end-customer payload; derive name/address from bilingual fields."""
    if not isinstance(item, dict):
        return {
            "id": getattr(item, "id", None),
            "name": _strip(getattr(item, "name", "")),
            "name_en": _strip(getattr(item, "name_en", "")),
            "name_ko": _strip(getattr(item, "name_ko", "")),
            "address": _strip(getattr(item, "address", "")),
            "address_en": _strip(getattr(item, "address_en", "")),
            "address_ko": _strip(getattr(item, "address_ko", "")),
            "postal_code": _strip(getattr(item, "postal_code", "")),
            "contact": _strip(getattr(item, "contact", "")),
            "phone": _strip(getattr(item, "phone", "")),
        }

    name_en = _strip(item.get("name_en"))
    name_ko = _strip(item.get("name_ko"))
    legacy_name = _strip(item.get("name"))
    if not name_en and not name_ko and legacy_name:
        name_en = legacy_name

    address_en = _strip(item.get("address_en"))
    address_ko = _strip(item.get("address_ko"))
    legacy_address = _strip(item.get("address"))
    if not address_en and not address_ko and legacy_address:
        address_en = legacy_address

    primary_name = name_en or name_ko
    primary_address = address_en or address_ko

    return {
        "id": item.get("id"),
        "name": primary_name,
        "name_en": name_en,
        "name_ko": name_ko,
        "address": primary_address,
        "address_en": address_en,
        "address_ko": address_ko,
        "postal_code": _strip(item.get("postal_code")),
        "contact": _strip(item.get("contact")),
        "phone": _strip(item.get("phone")),
    }


class EndCustomerSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(required=False, allow_null=True)
    display_name = serializers.SerializerMethodField()

    class Meta:
        model = EndCustomer
        fields = (
            "id",
            "name",
            "name_en",
            "name_ko",
            "display_name",
            "address",
            "address_en",
            "address_ko",
            "postal_code",
            "contact",
            "phone",
            "created_at",
        )
        read_only_fields = ("created_at", "display_name")
        extra_kwargs = {
            "name": {"required": False, "allow_blank": True},
            "name_en": {"required": False, "allow_blank": True},
            "name_ko": {"required": False, "allow_blank": True},
            "address": {"required": False, "allow_blank": True},
            "address_en": {"required": False, "allow_blank": True},
            "address_ko": {"required": False, "allow_blank": True},
            "contact": {"required": False, "allow_blank": True},
        }

    def get_display_name(self, obj):
        return obj.display_name

    def validate(self, attrs):
        name_en = _strip(attrs.get("name_en", getattr(self.instance, "name_en", "") if self.instance else ""))
        name_ko = _strip(attrs.get("name_ko", getattr(self.instance, "name_ko", "") if self.instance else ""))
        legacy_name = _strip(attrs.get("name"))

        if self.instance is not None:
            if "name_en" not in attrs:
                name_en = _strip(self.instance.name_en)
            if "name_ko" not in attrs:
                name_ko = _strip(self.instance.name_ko)

        if not name_en and not name_ko:
            if legacy_name:
                name_en = legacy_name
            else:
                raise serializers.ValidationError(
                    {"name_en": "请至少填写韩文名称或英文名称"}
                )

        address_en = _strip(attrs.get("address_en", getattr(self.instance, "address_en", "") if self.instance else ""))
        address_ko = _strip(attrs.get("address_ko", getattr(self.instance, "address_ko", "") if self.instance else ""))
        legacy_address = _strip(attrs.get("address"))

        if self.instance is not None:
            if "address_en" not in attrs:
                address_en = _strip(self.instance.address_en)
            if "address_ko" not in attrs:
                address_ko = _strip(self.instance.address_ko)

        if not address_en and not address_ko and legacy_address:
            address_en = legacy_address

        attrs["name_en"] = name_en
        attrs["name_ko"] = name_ko
        attrs["name"] = name_en or name_ko
        attrs["address_en"] = address_en
        attrs["address_ko"] = address_ko
        attrs["address"] = address_en or address_ko
        if "postal_code" in attrs:
            attrs["postal_code"] = _strip(attrs.get("postal_code"))
        if "contact" in attrs:
            attrs["contact"] = _strip(attrs.get("contact"))
        if "phone" in attrs:
            attrs["phone"] = _strip(attrs.get("phone"))
        return attrs


def validateEndCustomerList(value):
    names = []
    for raw in value or []:
        item = normalizeEndCustomerItem(raw)
        name = item["name"]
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
    update_fields = [
        "name",
        "name_en",
        "name_ko",
        "address",
        "address_en",
        "address_ko",
        "postal_code",
        "contact",
        "phone",
    ]

    for raw in items:
        payload = normalizeEndCustomerItem(raw)
        ec_id = payload.pop("id", None)
        if ec_id:
            ec = existing.get(ec_id)
            if ec is None:
                raise serializers.ValidationError(
                    {"end_customers": f"最终客户不存在或不属于该客户：{ec_id}"}
                )
            for key, val in payload.items():
                setattr(ec, key, val)
            ec.save(update_fields=update_fields)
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


class EndCustomerBriefSerializer(serializers.ModelSerializer):
    """订单列表等轻量场景：只返回展示所需字段。"""

    display_name = serializers.SerializerMethodField()

    class Meta:
        model = EndCustomer
        fields = ("id", "name", "display_name")
        read_only_fields = fields

    def get_display_name(self, obj):
        return obj.display_name


class CustomerBriefSerializer(serializers.ModelSerializer):
    """订单列表等轻量场景：只返回展示所需字段，不含终端客户明细。"""

    display_name = serializers.SerializerMethodField()

    class Meta:
        model = Customer
        fields = ("id", "name", "display_name")
        read_only_fields = fields

    def get_display_name(self, obj):
        return obj.display_name


class CustomerSerializer(serializers.ModelSerializer):
    end_customers = EndCustomerSerializer(many=True, required=False)
    display_name = serializers.SerializerMethodField()

    class Meta:
        model = Customer
        fields = (
            "id",
            "name",
            "name_ko",
            "name_en",
            "display_name",
            "address",
            "address_en",
            "address_ko",
            "postal_code",
            "contact",
            "phone",
            "created_at",
            "end_customers",
        )
        read_only_fields = ("id", "created_at", "display_name")
        # name/address 由 validate 根据双语字段（或兼容旧字段）推导
        extra_kwargs = {
            "name": {"required": False, "allow_blank": True, "validators": []},
            "name_ko": {"required": False, "allow_blank": True},
            "name_en": {"required": False, "allow_blank": True},
            "address": {"required": False, "allow_blank": True},
            "address_en": {"required": False, "allow_blank": True},
            "address_ko": {"required": False, "allow_blank": True},
        }

    def get_display_name(self, obj):
        return obj.display_name

    def validate(self, attrs):
        name_ko = _strip(attrs.get("name_ko", getattr(self.instance, "name_ko", "") or ""))
        name_en = _strip(attrs.get("name_en", getattr(self.instance, "name_en", "") or ""))
        legacy_name = _strip(attrs.get("name"))

        # Partial update: if a bilingual field is omitted, keep instance value
        if self.instance is not None:
            if "name_ko" not in attrs:
                name_ko = _strip(self.instance.name_ko)
            if "name_en" not in attrs:
                name_en = _strip(self.instance.name_en)

        if not name_ko and not name_en:
            if legacy_name:
                name_en = legacy_name
            else:
                raise serializers.ValidationError(
                    {"name_ko": "请至少填写韩文名称或英文名称"}
                )

        primary = name_en or name_ko
        qs = Customer.objects.filter(name=primary)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError({"name": "该公司名称已存在"})

        address_en = _strip(attrs.get("address_en", getattr(self.instance, "address_en", "") or ""))
        address_ko = _strip(attrs.get("address_ko", getattr(self.instance, "address_ko", "") or ""))
        legacy_address = _strip(attrs.get("address"))

        if self.instance is not None:
            if "address_en" not in attrs:
                address_en = _strip(self.instance.address_en)
            if "address_ko" not in attrs:
                address_ko = _strip(self.instance.address_ko)

        if not address_en and not address_ko and legacy_address:
            address_en = legacy_address

        attrs["name_ko"] = name_ko
        attrs["name_en"] = name_en
        attrs["name"] = primary
        attrs["address_en"] = address_en
        attrs["address_ko"] = address_ko
        attrs["address"] = address_en or address_ko
        return attrs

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
