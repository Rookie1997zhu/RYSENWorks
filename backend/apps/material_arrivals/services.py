"""来料新旧比对、预览暂存与确认覆盖。"""

from __future__ import annotations

import json
import uuid
from collections import defaultdict
from datetime import datetime, time
from decimal import Decimal

from django.core.cache import cache
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.db.models.functions import Trim, Upper
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.audit.models import AuditLog
from apps.audit.services import recordAudit
from apps.material_arrivals.models import ArrivalImport, ArrivalManualComplete, ArrivalReadState, ArrivalRow
from apps.material_arrivals.parser import arrival_status, parse_workbook

PREVIEW_TTL = 30 * 60
COMPARE_FIELDS = (
    "order_date",
    "total_price",
    "order_qty",
    "delivered_qty",
    "delay_qty",
    "plan_date",
    "supplier",
)
MAX_REMOVED_ROWS = 500


def normalizeOrderNo(value) -> str:
    """来料订单号和系统订单号比对前，去掉首尾空格并转成大写。"""
    return (value or "").strip().upper()


def arrivalOrderNorm():
    return Upper(Trim("customer_order_no"))


def systemOrderNorm():
    return Upper(Trim("order_no"))


class ArrivalManualCompleteError(Exception):
    def __init__(self, code, message, errors=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.errors = errors or {}


def arrival_norm_stats(norm):
    """按标准化订单号汇总全部来料行。没有行时返回 None。"""
    if not norm:
        return None
    stats = (
        ArrivalRow.objects.annotate(norm_no=arrivalOrderNorm())
        .filter(norm_no=norm)
        .aggregate(
            total=Count("id"),
            partial=Count("id", filter=Q(status=ArrivalRow.Status.PARTIAL)),
            pending=Count("id", filter=Q(status=ArrivalRow.Status.PENDING)),
        )
    )
    if not stats["total"]:
        return None
    return stats


def arrivalStatusForOrderNo(order_no):
    """与 order-status 单号口径一致：无行则返回 None。"""
    norm = normalizeOrderNo(order_no)
    if not norm:
        return None
    stats = (
        ArrivalRow.objects.annotate(norm_no=arrivalOrderNorm())
        .filter(norm_no=norm)
        .aggregate(
            total=Count("id"),
            complete=Count("id", filter=Q(status=ArrivalRow.Status.COMPLETE)),
            partial=Count("id", filter=Q(status=ArrivalRow.Status.PARTIAL)),
            pending=Count("id", filter=Q(status=ArrivalRow.Status.PENDING)),
        )
    )
    if not stats["total"]:
        return None
    return {
        "total": stats["total"],
        "complete": stats["complete"],
        "partial": stats["partial"],
        "pending": stats["pending"],
    }


def materialReadyOrderNorms():
    """已齐料的标准化订单号：有来料行且 partial=0、pending=0（与列表齐料角标一致）。"""
    return (
        ArrivalRow.objects.annotate(norm_no=arrivalOrderNorm())
        .values("norm_no")
        .annotate(
            total=Count("id"),
            partial=Count("id", filter=Q(status=ArrivalRow.Status.PARTIAL)),
            pending=Count("id", filter=Q(status=ArrivalRow.Status.PENDING)),
        )
        .filter(total__gt=0, partial=0, pending=0)
        .values_list("norm_no", flat=True)
    )


def materialShortOrderNorms():
    """来料未齐的标准化订单号：至少有一行部分到货或未到货。"""
    return (
        ArrivalRow.objects.filter(status__in=[ArrivalRow.Status.PARTIAL, ArrivalRow.Status.PENDING])
        .annotate(norm_no=arrivalOrderNorm())
        .values_list("norm_no", flat=True)
    )


def order_norm_linked(norm) -> bool:
    from apps.orders.models import Order

    return Order.objects.annotate(_norm=systemOrderNorm()).filter(_norm=norm).exists()


def confirm_manual_complete(customer_order_no, user) -> str:
    """未关联且该订单号下每一行都已到齐时，记下人工确认。已确认则直接返回。"""
    norm = normalizeOrderNo(customer_order_no)
    stats = arrival_norm_stats(norm)
    if stats is None:
        raise ArrivalManualCompleteError("ARRIVAL_MANUAL_COMPLETE_NOT_FOUND", "来料表里没有这个订单号")
    if order_norm_linked(norm):
        raise ArrivalManualCompleteError("ARRIVAL_MANUAL_COMPLETE_LINKED", "这个订单号已经对上系统订单")
    if stats["partial"] or stats["pending"]:
        raise ArrivalManualCompleteError("ARRIVAL_MANUAL_COMPLETE_NOT_READY", "还有未到齐的来料，不能标为已完成")
    actor = user if getattr(user, "is_authenticated", False) else None
    ArrivalManualComplete.objects.get_or_create(norm_no=norm, defaults={"confirmed_by": actor})
    return norm


def prune_manual_completes():
    """导入覆盖后，只保留仍然未关联且全部到齐的确认。"""
    confirmed = list(ArrivalManualComplete.objects.values_list("norm_no", flat=True))
    if not confirmed:
        return
    grouped = (
        ArrivalRow.objects.annotate(norm_no=arrivalOrderNorm())
        .filter(norm_no__in=confirmed)
        .values("norm_no")
        .annotate(
            total=Count("id"),
            partial=Count("id", filter=Q(status=ArrivalRow.Status.PARTIAL)),
            pending=Count("id", filter=Q(status=ArrivalRow.Status.PENDING)),
        )
    )
    ready = {row["norm_no"] for row in grouped if row["total"] and row["partial"] == 0 and row["pending"] == 0}
    if ready:
        from apps.orders.models import Order

        linked = set(
            Order.objects.annotate(_norm=systemOrderNorm()).filter(_norm__in=ready).values_list("_norm", flat=True)
        )
        ready -= linked
    if not ready:
        ArrivalManualComplete.objects.all().delete()
        return
    ArrivalManualComplete.objects.exclude(norm_no__in=ready).delete()


def _norm(value):
    if value is None or value == "":
        return None
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    return str(value)


def _deliveredBlank(value) -> bool:
    return _norm(value) is None


def _asDecimal(value, places=4) -> Decimal | None:
    if value is None or value == "":
        return None
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _mergePreservedDelivered(old: dict, new: dict) -> bool:
    """系统已有交货时一律保留，导入表交货不覆盖；返回是否发生保留。"""
    if _deliveredBlank(old.get("delivered_qty")):
        new["manual_changed_at"] = None
        return False
    delivered = _asDecimal(old.get("delivered_qty"), 4)
    order_qty = _asDecimal(new.get("order_qty"), 4)
    new["delivered_qty"] = delivered
    new["status"] = arrival_status(order_qty, delivered)
    if order_qty is not None and delivered is not None:
        new["delay_qty"] = (delivered - order_qty).quantize(Decimal("0.0001"))
    else:
        new["delay_qty"] = None
    new["manual_changed_at"] = old.get("manual_changed_at")
    new["delivered_preserved"] = True
    return True


def row_key(row) -> tuple:
    return (
        row.get("customer_order_no") or "",
        row.get("po_no") or "",
        row.get("part_name") or "",
        row.get("specification") or "",
        _norm(row.get("unit_price")),
    )


def _same(left, right) -> bool:
    for field in COMPARE_FIELDS:
        if _norm(left.get(field)) != _norm(right.get(field)):
            return False
    return True


def _previous_values(old: dict, new: dict) -> dict:
    values = {}
    for field in COMPARE_FIELDS:
        old_value = _norm(old.get(field))
        if old_value != _norm(new.get(field)):
            values[field] = old_value
    return values


def _removed_snapshot(row: dict) -> dict:
    return {
        "customer_order_no": row.get("customer_order_no") or "",
        "po_no": row.get("po_no") or "",
        "part_name": row.get("part_name") or "",
        "specification": row.get("specification") or "",
        "order_qty": _norm(row.get("order_qty")),
        "delivered_qty": _norm(row.get("delivered_qty")),
    }


def diff_rows(old_rows: list[dict], new_rows: list[dict]) -> dict:
    old_groups = defaultdict(list)
    new_groups = defaultdict(list)
    for row in old_rows:
        old_groups[row_key(row)].append(row)
    for row in new_rows:
        new_groups[row_key(row)].append(row)

    added = updated = removed = preserved_delivered_count = 0
    removed_rows = []
    for key in set(old_groups) | set(new_groups):
        olds = old_groups.get(key, [])
        news = new_groups.get(key, [])
        paired = min(len(olds), len(news))
        for index in range(paired):
            if _mergePreservedDelivered(olds[index], news[index]):
                preserved_delivered_count += 1
            if _same(olds[index], news[index]):
                news[index]["changed"] = False
                news[index]["previous_import_id"] = olds[index].get("changed_import_id")
                news[index]["change_kind"] = olds[index].get("change_kind") or ""
                news[index]["previous_values"] = olds[index].get("previous_values") or {}
                if news[index].get("manual_changed_at") is None:
                    news[index]["manual_changed_at"] = olds[index].get("manual_changed_at")
            else:
                news[index]["changed"] = True
                news[index]["previous_import_id"] = None
                news[index]["change_kind"] = "updated"
                news[index]["previous_values"] = _previous_values(olds[index], news[index])
                updated += 1
        for extra in news[paired:]:
            extra["changed"] = True
            extra["previous_import_id"] = None
            extra["change_kind"] = "added"
            extra["previous_values"] = {}
            extra["manual_changed_at"] = None
            added += 1
        for leftover in olds[paired:]:
            removed += 1
            if len(removed_rows) < MAX_REMOVED_ROWS:
                removed_rows.append(_removed_snapshot(leftover))
    return {
        "added_count": added,
        "updated_count": updated,
        "removed_count": removed,
        "changed_count": added + updated + removed,
        "preserved_delivered_count": preserved_delivered_count,
        "removed_rows": removed_rows,
        "removed_truncated": removed > MAX_REMOVED_ROWS,
    }


def _json_row(row: dict) -> dict:
    payload = {}
    for key, value in row.items():
        if isinstance(value, Decimal):
            payload[key] = format(value, "f")
        elif hasattr(value, "isoformat"):
            payload[key] = value.isoformat()
        else:
            payload[key] = value
    return payload


def _current_rows() -> list[dict]:
    rows = []
    for row in ArrivalRow.objects.all().order_by("row_no", "id"):
        rows.append(
            {
                "customer_order_no": row.customer_order_no,
                "po_no": row.po_no,
                "part_name": row.part_name,
                "specification": row.specification,
                "unit_price": row.unit_price,
                "order_date": row.order_date,
                "total_price": row.total_price,
                "order_qty": row.order_qty,
                "delivered_qty": row.delivered_qty,
                "delay_qty": row.delay_qty,
                "plan_date": row.plan_date,
                "supplier": row.supplier,
                "status": row.status,
                "changed_import_id": row.changed_import_id,
                "change_kind": row.change_kind,
                "previous_values": row.previous_values or {},
                "manual_changed_at": row.manual_changed_at,
            }
        )
    return rows


def build_preview(content: bytes, file_name: str) -> dict:
    parsed = parse_workbook(content)
    latest = ArrivalImport.objects.order_by("-id").first()
    counts = diff_rows(_current_rows(), parsed["rows"])
    token = uuid.uuid4().hex
    examples = []
    for row in parsed["rows"]:
        if not row.get("changed"):
            continue
        examples.append(
            {
                "row_no": row["row_no"],
                "customer_order_no": row["customer_order_no"],
                "part_name": row["part_name"],
                "delivered_qty": _norm(row.get("delivered_qty")),
                "change_kind": row.get("change_kind") or "",
                "changes": {
                    field: [old, _norm(row.get(field))]
                    for field, old in (row.get("previous_values") or {}).items()
                },
            }
        )
        if len(examples) >= 20:
            break
    for removed in counts.get("removed_rows") or []:
        if len(examples) >= 20:
            break
        examples.append(
            {
                "row_no": None,
                "customer_order_no": removed.get("customer_order_no") or "",
                "part_name": removed.get("part_name") or "",
                "delivered_qty": removed.get("delivered_qty"),
                "change_kind": "removed",
                "changes": {},
            }
        )
    cache.set(
        f"arrival-preview:{token}",
        json.dumps(
            {
                "file_name": file_name,
                "sheet_name": parsed["sheet_name"],
                "base_import_id": latest.pk if latest else None,
                "counts": counts,
                "rows": [_json_row(row) for row in parsed["rows"]],
                "content_b64": None,
            },
            ensure_ascii=False,
        ),
        PREVIEW_TTL,
    )
    # 原文件单独放缓存，避免和行数据挤在同一个 JSON 里难以定位。
    cache.set(f"arrival-preview-file:{token}", content, PREVIEW_TTL)
    return {
        "preview_token": token,
        "sheet_name": parsed["sheet_name"],
        "previous_sheet_name": latest.sheet_name if latest else "",
        "sheet_changed": bool(latest and latest.sheet_name != parsed["sheet_name"]),
        "row_count": len(parsed["rows"]),
        "problem_count": parsed["problem_count"],
        "problems": parsed["problems"],
        "examples": examples,
        **counts,
    }


def _loads_decimal(value, places):
    if value is None or value == "":
        return None
    quant = Decimal("1").scaleb(-places)
    return Decimal(str(value)).quantize(quant)


def _loads_datetime(value):
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    parsed = parse_datetime(str(value))
    if parsed is None:
        return None
    if timezone.is_naive(parsed):
        return timezone.make_aware(parsed, timezone.get_current_timezone())
    return parsed


def commit_preview(token: str, user, request) -> ArrivalImport:
    raw = cache.get(f"arrival-preview:{token}")
    content = cache.get(f"arrival-preview-file:{token}")
    if not raw or content is None:
        from apps.material_arrivals.parser import ArrivalImportError

        raise ArrivalImportError("ARRIVAL_IMPORT_PREVIEW_EXPIRED", "预览已过期，请重新上传")
    payload = json.loads(raw)
    latest = ArrivalImport.objects.order_by("-id").first()
    latest_id = latest.pk if latest else None
    if payload.get("base_import_id") != latest_id:
        from apps.material_arrivals.parser import ArrivalImportError

        raise ArrivalImportError("ARRIVAL_IMPORT_STALE", "已有新的导入，请重新预览", errors={})

    counts = payload["counts"]
    with transaction.atomic():
        record = ArrivalImport(
            actor=user if getattr(user, "is_authenticated", False) else None,
            file_name=(payload.get("file_name") or "arrival.xlsx")[:255],
            sheet_name=payload["sheet_name"][:100],
            row_count=len(payload["rows"]),
            added_count=counts["added_count"],
            updated_count=counts["updated_count"],
            removed_count=counts["removed_count"],
            changed_count=counts["changed_count"],
            removed_rows=counts.get("removed_rows") or [],
            removed_truncated=bool(counts.get("removed_truncated")),
        )
        record.source_file.save(record.file_name, ContentFile(content), save=False)
        record.save()
        ArrivalRow.objects.all().delete()
        batch = []
        for row in payload["rows"]:
            changed = bool(row.get("changed"))
            batch.append(
                ArrivalRow(
                    customer_order_no=row.get("customer_order_no") or "",
                    po_no=row.get("po_no") or "",
                    order_date=row.get("order_date") or None,
                    part_name=row.get("part_name") or "",
                    specification=row.get("specification") or "",
                    unit_price=_loads_decimal(row.get("unit_price"), 6),
                    total_price=_loads_decimal(row.get("total_price"), 6),
                    order_qty=_loads_decimal(row.get("order_qty"), 4),
                    delivered_qty=_loads_decimal(row.get("delivered_qty"), 4),
                    delay_qty=_loads_decimal(row.get("delay_qty"), 4),
                    plan_date=row.get("plan_date") or None,
                    supplier=row.get("supplier") or "",
                    row_no=row["row_no"],
                    status=row.get("status") or ArrivalRow.Status.PENDING,
                    changed_import_id=record.pk if changed else row.get("previous_import_id"),
                    change_kind=row.get("change_kind") or "",
                    previous_values=row.get("previous_values") or {},
                    manual_changed_at=_loads_datetime(row.get("manual_changed_at")),
                )
            )
            if len(batch) >= 500:
                ArrivalRow.objects.bulk_create(batch)
                batch = []
        if batch:
            ArrivalRow.objects.bulk_create(batch)
        prune_manual_completes()
        recordAudit(
            request,
            target_type="arrival_import",
            target_id=record.pk,
            action=AuditLog.Action.CREATE,
            changes={
                "sheet_name": ["", record.sheet_name],
                "added_count": [0, record.added_count],
                "updated_count": [0, record.updated_count],
                "removed_count": [0, record.removed_count],
            },
            target_label=record.file_name,
        )
    cache.delete(f"arrival-preview:{token}")
    cache.delete(f"arrival-preview-file:{token}")
    return record


def localDayStart(day=None):
    """本地自然日 00:00（带时区），用于「当天手动变更」过滤。"""
    day = day or timezone.localdate()
    return timezone.make_aware(datetime.combine(day, time.min), timezone.get_current_timezone())


def isManualChangedToday(obj, today_start=None) -> bool:
    if not getattr(obj, "manual_changed_at", None):
        return False
    start = today_start if today_start is not None else localDayStart()
    return obj.manual_changed_at >= start


def rowIsChanged(obj, seen_import_id=0, today_start=None) -> bool:
    if obj.changed_import_id and obj.changed_import_id > (seen_import_id or 0):
        return True
    return isManualChangedToday(obj, today_start=today_start)


def unread_count(user) -> int:
    from apps.orders.services import excludeSampleArrivalRows

    state = ArrivalReadState.objects.filter(user=user).first()
    seen_id = state.last_seen_import_id if state else 0
    total = (
        ArrivalImport.objects.filter(id__gt=seen_id or 0).aggregate(total=Sum("changed_count")).get("total")
    )
    import_unread = int(total or 0)
    today_start = localDayStart()
    manual_qs = excludeSampleArrivalRows(
        ArrivalRow.objects.filter(manual_changed_at__gte=today_start),
        user,
    )
    if state and state.seen_at:
        manual_qs = manual_qs.filter(manual_changed_at__gt=state.seen_at)
    return import_unread + manual_qs.count()


def mark_seen(user) -> None:
    latest = ArrivalImport.objects.order_by("-id").first()
    ArrivalReadState.objects.update_or_create(
        user=user,
        defaults={"last_seen_import": latest, "seen_at": timezone.now()},
    )
