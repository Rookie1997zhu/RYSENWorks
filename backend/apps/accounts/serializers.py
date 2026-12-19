from django.contrib.auth import get_user_model
from rest_framework import serializers
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer, TokenRefreshSerializer
from rest_framework_simplejwt.settings import api_settings

from apps.accounts.authentication import isTokenRevoked
from apps.accounts.models import LoginLog, WechatBinding
from apps.common.permission_registry import rolePermissionCodes
from apps.common.permissions import getRoleStageFilePermissionMap

User = get_user_model()

AVATAR_MAX_BYTES = 2 * 1024 * 1024
AVATAR_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp"}


def avatarUrl(user, request=None) -> str:
    """头像可读地址。OSS 走存储层本地签名，不探测对象是否存在。"""
    avatar = getattr(user, "avatar", None) if user else None
    if not avatar:
        return ""
    try:
        url = avatar.url
    except Exception:
        return ""
    if not url:
        return ""
    if url.startswith("http://") or url.startswith("https://"):
        return url
    if request is not None:
        return request.build_absolute_uri(url)
    return url


class MeProfileSerializer(serializers.ModelSerializer):
    """个人中心可自助修改的字段。"""

    class Meta:
        model = User
        fields = ("first_name", "email")


class UserSerializer(serializers.ModelSerializer):
    wechat_bound = serializers.SerializerMethodField()
    customer_name = serializers.CharField(source="customer.name", read_only=True, default="")
    file_view_stages = serializers.SerializerMethodField()
    permissions = serializers.SerializerMethodField()
    avatar_url = serializers.SerializerMethodField()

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
            "hire_date",
            "customer",
            "customer_name",
            "wechat_bound",
            "file_view_stages",
            "permissions",
            "avatar_url",
        )
        read_only_fields = (
            "id",
            "customer_name",
            "wechat_bound",
            "file_view_stages",
            "permissions",
            "avatar_url",
        )

    def get_avatar_url(self, obj):
        return avatarUrl(obj, self.context.get("request"))

    def get_wechat_bound(self, obj):
        return WechatBinding.objects.filter(user_id=obj.pk).exists()

    def get_file_view_stages(self, obj):
        return getRoleStageFilePermissionMap(obj.role)

    def get_permissions(self, obj):
        return rolePermissionCodes(obj.role)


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
            "hire_date",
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
        fields = ("first_name", "last_name", "role", "email", "is_active", "hire_date", "customer")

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


class AvatarUploadSerializer(serializers.Serializer):
    file = serializers.FileField()

    def validate_file(self, value):
        if value.size > AVATAR_MAX_BYTES:
            raise serializers.ValidationError("头像不能超过 2MB")
        content_type = (getattr(value, "content_type", "") or "").split(";")[0].strip().lower()
        if content_type == "image/jpg":
            content_type = "image/jpeg"
        if content_type not in AVATAR_CONTENT_TYPES:
            raise serializers.ValidationError("只支持 jpg、png、webp")
        from PIL import Image

        try:
            image = Image.open(value)
            image.verify()
        except Exception as exc:
            raise serializers.ValidationError("只支持 jpg、png、webp") from exc
        value.seek(0)
        return value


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
        if getattr(self.user, "role", None) == User.Role.BOT:
            raise serializers.ValidationError("Bot 账号禁止密码登录，请使用 Bot Token")
        data["user"] = UserSerializer(self.user).data
        return data


class RevocableTokenRefreshSerializer(TokenRefreshSerializer):
    """Refresh tokens issued before auth_revoked_at are rejected even if never blacklisted
    (e.g. issued before the blacklist app was installed)."""

    def validate(self, attrs):
        refresh = self.token_class(attrs["refresh"])
        user_id = refresh.payload.get(api_settings.USER_ID_CLAIM)
        user = User.objects.filter(**{api_settings.USER_ID_FIELD: user_id}).first() if user_id else None
        if user is not None and isTokenRevoked(user, refresh):
            raise TokenError("登录已失效，请重新登录")
        return super().validate(attrs)


class LoginLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = LoginLog
        fields = ("id", "user", "username", "method", "success", "reason", "ip", "user_agent", "client", "created_at")
        read_only_fields = fields


class LoginLogQuerySerializer(serializers.Serializer):
    search = serializers.CharField(required=False, allow_blank=True, default="")
    success = serializers.BooleanField(required=False, allow_null=True, default=None)
    method = serializers.ChoiceField(choices=LoginLog.Method.choices, required=False, allow_blank=True, default="")
    user = serializers.IntegerField(required=False, allow_null=True, default=None)
    days = serializers.IntegerField(required=False, default=30, min_value=1, max_value=365)


class WechatLoginSerializer(serializers.Serializer):
    code = serializers.CharField(min_length=1, max_length=128)


class WechatBindSerializer(serializers.Serializer):
    username = serializers.CharField(min_length=1, max_length=150)
    password = serializers.CharField(min_length=1)
    bind_ticket = serializers.CharField(min_length=1, max_length=128)
