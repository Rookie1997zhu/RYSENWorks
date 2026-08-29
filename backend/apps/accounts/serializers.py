from django.contrib.auth import get_user_model
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from apps.accounts.models import WechatBinding
from apps.common.permissions import getRoleStageFilePermissionMap

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    wechat_bound = serializers.SerializerMethodField()
    customer_name = serializers.CharField(source="customer.name", read_only=True, default="")
    file_view_stages = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "first_name",
            "last_name",
            "role",
            "email",
            "is_active",
            "customer",
            "customer_name",
            "wechat_bound",
            "file_view_stages",
        )
        read_only_fields = ("id", "customer_name", "wechat_bound", "file_view_stages")

    def get_wechat_bound(self, obj):
        return WechatBinding.objects.filter(user_id=obj.pk).exists()

    def get_file_view_stages(self, obj):
        return getRoleStageFilePermissionMap(obj.role)


def _validateCustomerBinding(role, customer):
    if role == User.Role.CUSTOMER:
        if not customer:
            raise serializers.ValidationError({"customer": "客户角色必须绑定客户"})
    elif customer:
        raise serializers.ValidationError({"customer": "仅客户角色可绑定客户"})


class UserCreateSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=6)

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "password",
            "first_name",
            "last_name",
            "role",
            "email",
            "is_active",
            "customer",
        )

    def validate_role(self, value):
        valid = {c[0] for c in User.Role.choices}
        if value not in valid:
            raise serializers.ValidationError("无效角色")
        return value

    def validate(self, attrs):
        role = attrs.get("role", User.Role.PURCHASE)
        customer = attrs.get("customer")
        _validateCustomerBinding(role, customer)
        if role != User.Role.CUSTOMER:
            attrs["customer"] = None
        return attrs

    def create(self, validated_data):
        password = validated_data.pop("password")
        user = User(**validated_data)
        user.is_staff = validated_data.get("role") == User.Role.ADMIN
        user.set_password(password)
        user.save()
        return user


class UserUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "role", "email", "is_active", "customer")

    def validate_role(self, value):
        valid = {c[0] for c in User.Role.choices}
        if value not in valid:
            raise serializers.ValidationError("无效角色")
        return value

    def validate(self, attrs):
        role = attrs.get("role", self.instance.role if self.instance else User.Role.PURCHASE)
        customer = attrs.get("customer", getattr(self.instance, "customer", None) if self.instance else None)
        if "customer" not in attrs and self.instance:
            customer = self.instance.customer
        _validateCustomerBinding(role, customer)
        if role != User.Role.CUSTOMER:
            attrs["customer"] = None
        return attrs

    def update(self, instance, validated_data):
        role = validated_data.get("role", instance.role)
        instance = super().update(instance, validated_data)
        instance.is_staff = role == User.Role.ADMIN
        instance.save(update_fields=["is_staff"])
        return instance


class ResetPasswordSerializer(serializers.Serializer):
    password = serializers.CharField(min_length=6)


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["role"] = user.role
        token["username"] = user.username
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        data["user"] = UserSerializer(self.user).data
        return data


class WechatLoginSerializer(serializers.Serializer):
    code = serializers.CharField(min_length=1, max_length=128)


class WechatBindSerializer(serializers.Serializer):
    username = serializers.CharField(min_length=1, max_length=150)
    password = serializers.CharField(min_length=1)
    bind_ticket = serializers.CharField(min_length=1, max_length=128)
