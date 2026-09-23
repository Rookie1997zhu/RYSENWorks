from django.db import transaction
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.accounts.models import RolePermission
from apps.audit.services import recordAudit
from apps.common.permission_registry import (
    CONFIGURABLE_ROLES,
    PERMISSION_BY_CODE,
    buildRolePermissionMatrix,
    clearRolePermissionCache,
    resolveRolePermissions,
)
from apps.common.permissions import IsAdminRole
from apps.common.response import ok
from apps.console.serializers import RolePermissionMatrixUpdateSerializer


class RolePermissionMatrixView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def get(self, request):
        return ok(buildRolePermissionMatrix(), request=request)

    @transaction.atomic
    def put(self, request):
        serializer = RolePermissionMatrixUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        items = serializer.validated_data["items"]

        before = {
            role: resolveRolePermissions(role)
            for role in CONFIGURABLE_ROLES
        }

        touched_roles = set()
        for item in items:
            role = item["role"]
            code = item["code"]
            allowed = item["allowed"]
            touched_roles.add(role)
            default = bool(PERMISSION_BY_CODE[code].defaults.get(role, False))
            if allowed == default:
                RolePermission.objects.filter(role=role, code=code).delete()
            else:
                RolePermission.objects.update_or_create(
                    role=role,
                    code=code,
                    defaults={"allowed": allowed},
                )

        for role in touched_roles:
            clearRolePermissionCache(role)

        after = {
            role: resolveRolePermissions(role)
            for role in CONFIGURABLE_ROLES
        }
        changes = {}
        for role in CONFIGURABLE_ROLES:
            for code, value in after[role].items():
                if before[role].get(code) != value:
                    changes[f"{role}.{code}"] = [before[role].get(code), value]
        if changes:
            recordAudit(
                request,
                target_type="role_permission",
                target_id="matrix",
                changes=changes,
                target_label="功能权限矩阵",
            )
        return ok(buildRolePermissionMatrix(), message="已保存", request=request)
