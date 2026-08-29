from rest_framework import serializers

from apps.accounts.models import RoleStageFilePermission, User
from apps.common.permissions import (
    ALL_WORK_STAGES,
    CONFIGURABLE_FILE_ROLES,
    REQUIRED_FILE_VIEW_STAGES,
    getRoleStageFilePermissionMap,
)


class RoleStageFilePermissionItemSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=[(r, r) for r in CONFIGURABLE_FILE_ROLES])
    stage = serializers.ChoiceField(choices=RoleStageFilePermission.Stage.choices)
    can_view = serializers.BooleanField()


class RoleStageFilePermissionMatrixSerializer(serializers.Serializer):
    items = RoleStageFilePermissionItemSerializer(many=True)

    def validate_items(self, value):
        seen = set()
        for item in value:
            key = (item["role"], item["stage"])
            if key in seen:
                raise serializers.ValidationError("存在重复的角色与阶段组合")
            seen.add(key)
            required = REQUIRED_FILE_VIEW_STAGES.get(item["role"], set())
            if item["stage"] in required and not item["can_view"]:
                raise serializers.ValidationError(
                    f"角色 {item['role']} 的负责阶段 {item['stage']} 必须保持可查看"
                )
        return value


def buildPermissionMatrixPayload() -> list[dict]:
    rows = []
    for role in sorted(CONFIGURABLE_FILE_ROLES):
        stage_map = getRoleStageFilePermissionMap(role)
        for stage in sorted(ALL_WORK_STAGES):
            rows.append(
                {
                    "role": role,
                    "stage": stage,
                    "can_view": stage_map.get(stage, False),
                    "locked": stage in REQUIRED_FILE_VIEW_STAGES.get(role, set()),
                }
            )
    return rows
