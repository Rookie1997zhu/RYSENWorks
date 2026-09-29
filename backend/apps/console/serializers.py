import re

from rest_framework import serializers

from apps.console.models import ReleaseJob
from apps.common.permission_registry import (
    ALL_PERMISSION_CODES,
    CONFIGURABLE_ROLES,
    PERMISSION_BY_CODE,
    PERMISSIONS,
)
from apps.common.system_settings import AI_PROVIDERS

RUN_AT_PATTERN = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
def _offsetListField():
    return serializers.ListField(
        child=serializers.IntegerField(min_value=-30, max_value=90), required=False, max_length=10
    )


class ReminderConfigSerializer(serializers.Serializer):
    enabled = serializers.BooleanField(required=False)
    run_at = serializers.CharField(required=False, max_length=5)
    delivery_offsets = _offsetListField()
    milestone_offsets = _offsetListField()
    overdue_days = serializers.IntegerField(required=False, min_value=0, max_value=365)
    attention_ahead_days = serializers.IntegerField(required=False, min_value=1, max_value=90)
    attention_overdue_days = serializers.IntegerField(required=False, min_value=1, max_value=365)

    def validate_run_at(self, value):
        if not RUN_AT_PATTERN.match(value):
            raise serializers.ValidationError("时间格式应为 HH:MM")
        return value

    def _uniqueSorted(self, values):
        return sorted(set(values), reverse=True)

    def validate_delivery_offsets(self, value):
        return self._uniqueSorted(value)

    def validate_milestone_offsets(self, value):
        return self._uniqueSorted(value)


class AiConfigSerializer(serializers.Serializer):
    provider = serializers.ChoiceField(choices=AI_PROVIDERS, required=False)
    model = serializers.CharField(required=False, max_length=100)
    # write-only; blank keeps the stored key. Never echoed back.
    api_key = serializers.CharField(required=False, allow_blank=True, max_length=256, write_only=True)
    clear_api_key = serializers.BooleanField(required=False, default=False)
    weekly_report_enabled = serializers.BooleanField(required=False)
    weekly_report_weekday = serializers.IntegerField(required=False, min_value=0, max_value=6)

    def validate_model(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("模型名不能为空")
        return value


class RolePermissionItemSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=[(r, r) for r in CONFIGURABLE_ROLES])
    code = serializers.ChoiceField(choices=[(c, c) for c in ALL_PERMISSION_CODES])
    allowed = serializers.BooleanField()


class RolePermissionMatrixUpdateSerializer(serializers.Serializer):
    items = RolePermissionItemSerializer(many=True)

    def validate_items(self, value):
        by_role: dict[str, dict[str, bool]] = {role: {} for role in CONFIGURABLE_ROLES}
        seen = set()
        for item in value:
            key = (item["role"], item["code"])
            if key in seen:
                raise serializers.ValidationError("存在重复的角色与权限码组合")
            seen.add(key)
            by_role[item["role"]][item["code"]] = item["allowed"]

        # merge with current resolved map so partial updates still satisfy depends_on
        from apps.common.permission_registry import resolveRolePermissions

        for role, overrides in by_role.items():
            if not overrides:
                continue
            merged = {**resolveRolePermissions(role), **overrides}
            for code, allowed in overrides.items():
                definition = PERMISSION_BY_CODE[code]
                if definition.locked and allowed != bool(definition.defaults.get(role, False)):
                    raise serializers.ValidationError(f"{role}.{code} 为锁定权限，不可修改")
                if allowed and definition.depends_on and not merged.get(definition.depends_on):
                    raise serializers.ValidationError(
                        f"勾选 {code} 前须先勾选 {definition.depends_on}"
                    )
                if not allowed:
                    dependents = [
                        item.code
                        for item in PERMISSIONS
                        if item.depends_on == code and merged.get(item.code)
                    ]
                    if dependents:
                        raise serializers.ValidationError(
                            f"取消 {code} 前须先取消：{', '.join(dependents)}"
                        )
        return value


class ReleaseCreateSerializer(serializers.Serializer):
    target = serializers.ChoiceField(choices=["frontend", "backend", "all"])
    password = serializers.CharField(write_only=True, trim_whitespace=False)


class ReleaseJobSerializer(serializers.ModelSerializer):
    requested_by_name = serializers.SerializerMethodField()

    class Meta:
        model = ReleaseJob
        fields = (
            "id",
            "target",
            "status",
            "requested_by_name",
            "created_at",
            "started_at",
            "finished_at",
            "migrations_applied",
            "backup_file",
            "error_code",
        )
        read_only_fields = fields

    def get_requested_by_name(self, obj):
        user = obj.requested_by
        return user.username if user else ""


class ReleaseJobDetailSerializer(ReleaseJobSerializer):
    class Meta(ReleaseJobSerializer.Meta):
        fields = ReleaseJobSerializer.Meta.fields + ("log",)
        read_only_fields = fields
