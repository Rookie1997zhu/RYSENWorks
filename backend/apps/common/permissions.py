from rest_framework.permissions import BasePermission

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


class CanOperateInventory(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role in ("warehouse", "admin")
        )


# Backward-compatible alias
IsWarehouseOrAdmin = CanOperateInventory


def canUploadOrAdvance(user, stage: str) -> bool:
    if not user or not user.is_authenticated:
        return False
    if user.role == "admin":
        return stage in ALL_WORK_STAGES
    allowed = ROLE_STAGE_MAP.get(user.role)
    return allowed is not None and stage in allowed


def canRollback(user, current_stage: str) -> bool:
    """回档权限：对「上一阶段」有推进权限的人，可撤销自己刚推进的误触。"""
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
