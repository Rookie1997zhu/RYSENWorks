"""Role × module × action permission registry.

Defaults mirror current hard-coded behaviour so an empty RolePermission table
keeps every role's access identical to pre-matrix behaviour.
Stage advance/rollback/upload stay on ROLE_STAGE_MAP and are not listed here.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass

from django.core.cache import cache

CONFIGURABLE_ROLES = ("purchase", "warehouse", "production")
INTERNAL_ROLES = CONFIGURABLE_ROLES
CACHE_TTL = 600
CACHE_KEY_PREFIX = "role_perms:v2:"


def _cacheEnabled() -> bool:
    # Django does not always set settings.TESTING; skip Redis during manage.py test
    return "test" not in sys.argv


@dataclass(frozen=True)
class PermissionDef:
    code: str
    module: str
    action: str
    defaults: dict[str, bool]
    locked: bool = False
    depends_on: str | None = None


def _all(value: bool) -> dict[str, bool]:
    return {role: value for role in INTERNAL_ROLES}


def _only(*roles: str) -> dict[str, bool]:
    return {role: role in roles for role in INTERNAL_ROLES}


PERMISSIONS: tuple[PermissionDef, ...] = (
    PermissionDef("order.view", "order", "view", _all(True), locked=True),
    PermissionDef("order.create", "order", "create", _all(True), depends_on="order.view"),
    PermissionDef("order.edit", "order", "edit", _all(False), depends_on="order.view"),
    PermissionDef("order.delete", "order", "delete", _all(False), depends_on="order.view"),
    PermissionDef("order.meta_edit", "order_meta", "edit", _all(True), depends_on="order.view"),
    PermissionDef("attachment.review", "attachment", "review", _all(False)),
    PermissionDef("pi.view", "pi", "view", _all(True)),
    PermissionDef("pi.create", "pi", "create", _all(False), depends_on="pi.view"),
    PermissionDef("pi.edit", "pi", "edit", _all(False), depends_on="pi.view"),
    PermissionDef("pi.delete", "pi", "delete", _all(False), depends_on="pi.view"),
    PermissionDef("ordersheet.view", "ordersheet", "view", _all(True)),
    PermissionDef("ordersheet.create", "ordersheet", "create", _all(False), depends_on="ordersheet.view"),
    PermissionDef("ordersheet.edit", "ordersheet", "edit", _all(False), depends_on="ordersheet.view"),
    PermissionDef("ordersheet.delete", "ordersheet", "delete", _all(False), depends_on="ordersheet.view"),
    PermissionDef("bom.view", "bom", "view", _all(True)),
    PermissionDef("bom.create", "bom", "create", _only("purchase"), depends_on="bom.view"),
    PermissionDef("bom.edit", "bom", "edit", _only("purchase"), depends_on="bom.view"),
    PermissionDef("bom.delete", "bom", "delete", _only("purchase"), depends_on="bom.view"),
    PermissionDef("shipment.view", "shipment", "view", _all(True)),
    PermissionDef("shipment.create", "shipment", "create", _only("warehouse"), depends_on="shipment.view"),
    PermissionDef("shipment.edit", "shipment", "edit", _only("warehouse"), depends_on="shipment.view"),
    PermissionDef("shipment.delete", "shipment", "delete", _only("warehouse"), depends_on="shipment.view"),
    # customer.view only gates the customers page/menu; picker list stays IsNotCustomerRole
    PermissionDef("customer.view", "customer", "view", _all(False)),
    PermissionDef("customer.create", "customer", "create", _all(False), depends_on="customer.view"),
    PermissionDef("customer.edit", "customer", "edit", _all(False), depends_on="customer.view"),
    PermissionDef("customer.delete", "customer", "delete", _all(False), depends_on="customer.view"),
    PermissionDef("inventory.view", "inventory", "view", _all(True)),
    PermissionDef("inventory.edit", "inventory", "edit", _only("warehouse"), depends_on="inventory.view"),
    PermissionDef("inventory.delete", "inventory", "delete", _only("warehouse"), depends_on="inventory.view"),
    PermissionDef("holiday.manage", "holiday", "manage", _all(False)),
    PermissionDef("arrival.import", "arrival", "import", _only("purchase")),
    PermissionDef("arrival.adjust", "arrival", "adjust", _only("purchase", "warehouse")),
)

PERMISSION_BY_CODE = {item.code: item for item in PERMISSIONS}
ALL_PERMISSION_CODES = tuple(item.code for item in PERMISSIONS)
MODULES = tuple(dict.fromkeys(item.module for item in PERMISSIONS))


def cacheKey(role: str) -> str:
    return f"{CACHE_KEY_PREFIX}{role}"


def clearRolePermissionCache(role: str | None = None) -> None:
    if role:
        cache.delete(cacheKey(role))
        return
    for item in CONFIGURABLE_ROLES:
        cache.delete(cacheKey(item))


def _defaultMap(role: str) -> dict[str, bool]:
    if role == "admin":
        return {code: True for code in ALL_PERMISSION_CODES}
    if role not in INTERNAL_ROLES:
        return {code: False for code in ALL_PERMISSION_CODES}
    return {item.code: bool(item.defaults.get(role, False)) for item in PERMISSIONS}


def resolveRolePermissions(role: str) -> dict[str, bool]:
    """Merge registry defaults with RolePermission overrides. Admin = all True."""
    base = _defaultMap(role)
    if role == "admin" or role not in INTERNAL_ROLES:
        return base
    if _cacheEnabled():
        cached = cache.get(cacheKey(role))
        if isinstance(cached, dict):
            return cached
    from apps.accounts.models import RolePermission

    overrides = {
        row.code: row.allowed
        for row in RolePermission.objects.filter(role=role, code__in=ALL_PERMISSION_CODES)
    }
    result = {**base, **overrides}
    for item in PERMISSIONS:
        if item.locked:
            result[item.code] = bool(item.defaults.get(role, False))
    if _cacheEnabled():
        cache.set(cacheKey(role), result, CACHE_TTL)
    return result


def roleHasPermission(role: str, code: str) -> bool:
    if role == "admin":
        return code in PERMISSION_BY_CODE
    if code not in PERMISSION_BY_CODE:
        return False
    return bool(resolveRolePermissions(role).get(code, False))


def rolePermissionCodes(role: str) -> list[str]:
    return [code for code, allowed in resolveRolePermissions(role).items() if allowed]


def userHasPermission(user, code: str) -> bool:
    if not user or not getattr(user, "is_authenticated", False):
        return False
    return roleHasPermission(getattr(user, "role", ""), code)


def buildRolePermissionMatrix() -> dict:
    """Payload for the console matrix UI."""
    roles = []
    for role in CONFIGURABLE_ROLES:
        resolved = resolveRolePermissions(role)
        cells = []
        for item in PERMISSIONS:
            cells.append(
                {
                    "code": item.code,
                    "module": item.module,
                    "action": item.action,
                    "allowed": bool(resolved.get(item.code, False)),
                    "locked": item.locked,
                    "depends_on": item.depends_on,
                }
            )
        roles.append({"role": role, "cells": cells})
    return {
        "roles": roles,
        "modules": list(MODULES),
        "codes": list(ALL_PERMISSION_CODES),
        "dependencies": {item.code: item.depends_on for item in PERMISSIONS if item.depends_on},
    }
