from rest_framework.permissions import BasePermission

from apps.common.permission_registry import userHasPermission

STAGE_ORDER = "order"
STAGE_PURCHASE = "purchase"
STAGE_WAREHOUSE = "warehouse"
STAGE_PRODUCTION = "production"
STAGE_SHIPPING = "shipping"

ROLE_CUSTOMER = "customer"

ROLE_STAGE_MAP = {
    "purchase": {STAGE_PURCHASE},
    "warehouse": {STAGE_WAREHOUSE, STAGE_SHIPPING},
    "production": {STAGE_PRODUCTION},
}

ALL_WORK_STAGES = {
    STAGE_ORDER,
    STAGE_PURCHASE,
    STAGE_WAREHOUSE,
    STAGE_PRODUCTION,
    STAGE_SHIPPING,
}

CONFIGURABLE_FILE_ROLES = {"purchase", "warehouse", "production", "customer"}

REQUIRED_FILE_VIEW_STAGES = {
    "purchase": {STAGE_PURCHASE},
    "warehouse": {STAGE_WAREHOUSE, STAGE_SHIPPING},
    "production": {STAGE_PRODUCTION},
}

STAGE_FLOW = [
    STAGE_ORDER,
    STAGE_PURCHASE,
    STAGE_WAREHOUSE,
    STAGE_PRODUCTION,
    STAGE_SHIPPING,
    "done",
]


def isCustomerRole(user) -> bool:
    return bool(user and user.is_authenticated and user.role == ROLE_CUSTOMER)


class IsAdminRole(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.role == "admin")


class IsNotCustomerRole(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and not isCustomerRole(request.user))


class IsProductionOrAdmin(BasePermission):
    """生产报工写入与不良报告模板下载：仅生产角色或管理员。"""

    message = "无权限"

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and getattr(user, "role", None) in ("admin", "production")
        )


class IsPurchaseOrAdmin(BasePermission):
    """采购单提取核对：仅采购角色或管理员。"""

    message = "无权限"

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and getattr(user, "role", None) in ("admin", "purchase")
        )


class CanOperateInventory(BasePermission):
    """Kept for call sites that have not migrated; prefers inventory.edit when available."""

    def has_permission(self, request, view):
        return userHasPermission(request.user, "inventory.edit")


IsWarehouseOrAdmin = CanOperateInventory


class RequirePermission(BasePermission):
    """Map HTTP method and/or view action to a permission code.

    View attributes (first match wins):
    - permission_code: str — single code for every method
    - permission_map: dict — keys are HTTP methods ("GET") and/or actions ("create")
    Admin always passes; customer always fails for matrix codes.
    """

    message = "无权限"

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.user.role == "admin":
            return True
        if isCustomerRole(request.user):
            return False
        code = getattr(view, "permission_code", None)
        mapping = getattr(view, "permission_map", None) or {}
        action = getattr(view, "action", None)
        if action and action in mapping:
            code = mapping[action]
        elif request.method in mapping:
            code = mapping[request.method]
        if not code:
            return False
        return userHasPermission(request.user, code)


def canUploadOrAdvance(user, stage: str) -> bool:
    if not user or not user.is_authenticated:
        return False
    if user.role == "admin":
        return stage in ALL_WORK_STAGES
    if user.role == "bot":
        binding = getattr(user, "_bot_binding", None)
        if binding is None:
            from apps.bots.services import getBotBinding

            binding = getBotBinding(user)
        return bool(binding and binding.canUploadStage(stage))
    allowed = ROLE_STAGE_MAP.get(user.role)
    return allowed is not None and stage in allowed


def canRollback(user, current_stage: str) -> bool:
    if not user or not user.is_authenticated:
        return False
    if current_stage not in STAGE_FLOW or current_stage == STAGE_ORDER:
        return False
    prev = STAGE_FLOW[STAGE_FLOW.index(current_stage) - 1]
    return canUploadOrAdvance(user, prev)


def canDeleteAttachment(user, attachment) -> bool:
    if not user or not user.is_authenticated:
        return False
    if user.role == "admin":
        return True
    return attachment.uploaded_by_id == user.id


def _defaultCanViewStage(role: str, stage: str) -> bool:
    if role == "admin":
        return True
    if role == ROLE_CUSTOMER:
        return False
    return True


def getRoleStageFilePermissionMap(role: str) -> dict[str, bool]:
    if role == "admin":
        return {stage: True for stage in ALL_WORK_STAGES}
    from apps.accounts.models import RoleStageFilePermission

    stored = {
        row.stage: row.can_view
        for row in RoleStageFilePermission.objects.filter(role=role)
    }
    result = {}
    for stage in ALL_WORK_STAGES:
        result[stage] = stored.get(stage, _defaultCanViewStage(role, stage))
    required = REQUIRED_FILE_VIEW_STAGES.get(role, set())
    for stage in required:
        result[stage] = True
    return result


def canViewStageFiles(user, stage: str) -> bool:
    if not user or not user.is_authenticated:
        return False
    if stage not in ALL_WORK_STAGES:
        return False
    if user.role == "admin":
        return True
    if user.role == "bot":
        binding = getattr(user, "_bot_binding", None)
        if binding is None:
            from apps.bots.services import getBotBinding

            binding = getBotBinding(user)
        return bool(binding and binding.canViewStage(stage))
    return getRoleStageFilePermissionMap(user.role).get(stage, False)


def getRequiredFileViewStages(role: str) -> set[str]:
    return set(REQUIRED_FILE_VIEW_STAGES.get(role, set()))
