"""Audit helpers. Recording never raises: a failed audit write is logged, the business write proceeds."""

import datetime
import logging
from decimal import Decimal

from apps.audit.models import AuditLog

logger = logging.getLogger(__name__)

MAX_VALUE_CHARS = 500


def _jsonValue(value):
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, Decimal):
        return format(value.normalize(), "f") if value == value.to_integral() else str(value)
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.isoformat()
    if isinstance(value, (list, tuple)):
        return [_jsonValue(item) for item in value]
    return str(value)[:MAX_VALUE_CHARS]


def _comparable(value):
    """Normalize so that Decimal('1.50') == '1.5' == 1.5 do not produce noise diffs."""
    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        return Decimal(str(value)).normalize()
    if isinstance(value, str):
        try:
            return Decimal(value).normalize()
        except (ArithmeticError, ValueError):
            return value
    return value


def snapshot(instance, fields) -> dict:
    values = {}
    for field in fields:
        model_field = instance._meta.get_field(field)
        values[field] = _jsonValue(model_field.value_from_object(instance))
    return values


def snapshotRows(rows, key_field, fields, prefix) -> dict:
    """Flatten child rows (e.g. PI lines) to {'items#3.unit_price': value} so they diff like fields."""
    values = {}
    for row in rows:
        key = getattr(row, key_field)
        for field in fields:
            values[f"{prefix}#{key}.{field}"] = _jsonValue(getattr(row, field))
    return values


def diffValues(before: dict, after: dict, fields=None) -> dict:
    keys = list(fields) if fields else sorted(set(before) | set(after))
    changes = {}
    for key in keys:
        old, new = before.get(key), after.get(key)
        if _comparable(old) != _comparable(new):
            changes[key] = [_jsonValue(old), _jsonValue(new)]
    return changes


def recordAudit(
    request,
    *,
    target_type,
    target_id,
    action=AuditLog.Action.UPDATE,
    changes=None,
    target_label="",
    order=None,
) -> AuditLog | None:
    try:
        from apps.accounts.security import clientIp

        user = getattr(request, "user", None)
        actor = user if user is not None and user.is_authenticated else None
        return AuditLog.objects.create(
            actor=actor,
            actor_name=getattr(actor, "username", "") if actor else "",
            action=action,
            target_type=target_type,
            target_id=str(target_id or ""),
            target_label=str(target_label or "")[:200],
            order=order,
            changes=changes or {},
            ip=clientIp(request),
            request_id=str(getattr(request, "request_id", "") or "")[:64],
        )
    except Exception:
        logger.exception("audit record failed target=%s#%s action=%s", target_type, target_id, action)
        return None


def recordAuditChanges(
    request,
    instance,
    before: dict,
    after: dict,
    *,
    fields=None,
    action=AuditLog.Action.UPDATE,
    target_type=None,
    target_label=None,
    order=None,
) -> AuditLog | None:
    """Diff before/after and write one log row; updates without effective change are skipped."""
    changes = diffValues(before, after, fields)
    if action == AuditLog.Action.UPDATE and not changes:
        return None
    return recordAudit(
        request,
        target_type=target_type or instance._meta.model_name,
        target_id=instance.pk,
        action=action,
        changes=changes,
        target_label=target_label if target_label is not None else str(instance),
        order=order,
    )
