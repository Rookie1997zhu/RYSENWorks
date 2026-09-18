"""日期提醒：按档位扫描交期 / 节点，幂等写入站内通知。"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.notifications.models import Notification, OrderDateReminderLog
from apps.notifications.services import create_notification
from apps.orders.attention import (
    deliveryAttentionQuerySet,
    milestoneAttentionQuerySet,
    offsetDays,
)
from apps.orders.models import Order, OrderMilestone

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ReminderCandidate:
    kind: str
    order: Order
    milestone: OrderMilestone | None
    target_date: date
    offset_days: int
    event_type: str
    summary: str


def parseReminderOffsets(values) -> list[int]:
    return sorted({int(v) for v in (values or [])})


def _milestoneLabel(milestone: OrderMilestone) -> str:
    title = (milestone.title or "").strip()
    if title:
        return title
    return milestone.get_kind_display()


def buildDeliverySummary(order: Order, offset: int, target_date: date) -> str:
    order_no = order.order_no or str(order.pk)
    if offset > 0:
        return f"订单 {order_no} 将于 {offset} 天后到交期（{target_date.isoformat()}）"
    if offset == 0:
        return f"订单 {order_no} 今天到交期"
    return f"订单 {order_no} 已逾期 {abs(offset)} 天（交期 {target_date.isoformat()}）"


def buildMilestoneSummary(order: Order, milestone: OrderMilestone, offset: int, target_date: date) -> str:
    order_no = order.order_no or str(order.pk)
    label = _milestoneLabel(milestone)
    if offset > 0:
        return f"订单 {order_no} 的{label}将于 {offset} 天后到期（{target_date.isoformat()}）"
    if offset == 0:
        return f"订单 {order_no} 的{label}今天到期"
    return f"订单 {order_no} 的{label}已逾期 {abs(offset)} 天（{target_date.isoformat()}）"


def _shouldRemind(
    offset: int,
    offsets: list[int],
    overdue_days: int,
    *,
    unlimited_overdue: bool = False,
) -> bool:
    if offset >= 0:
        return offset in offsets
    if unlimited_overdue:
        return True
    return offset >= -max(0, int(overdue_days))


def collectDeliveryReminders(today: date) -> list[ReminderCandidate]:
    offsets = parseReminderOffsets(getattr(settings, "REMINDER_DELIVERY_OFFSETS", [7, 3, 1, 0]))
    overdue_days = int(getattr(settings, "REMINDER_OVERDUE_DAYS", 3))
    ahead_days = max([o for o in offsets if o >= 0], default=0)
    qs = deliveryAttentionQuerySet(today, ahead_days=ahead_days)
    results: list[ReminderCandidate] = []
    for order in qs:
        offset = offsetDays(order.delivery_date, today)
        if not _shouldRemind(offset, offsets, overdue_days, unlimited_overdue=True):
            continue
        results.append(
            ReminderCandidate(
                kind=OrderDateReminderLog.Kind.DELIVERY,
                order=order,
                milestone=None,
                target_date=order.delivery_date,
                offset_days=offset,
                event_type=Notification.EventType.DELIVERY_DUE,
                summary=buildDeliverySummary(order, offset, order.delivery_date),
            )
        )
    return results


def collectMilestoneReminders(today: date) -> list[ReminderCandidate]:
    offsets = parseReminderOffsets(getattr(settings, "REMINDER_MILESTONE_OFFSETS", [3, 1, 0]))
    overdue_days = int(getattr(settings, "REMINDER_OVERDUE_DAYS", 3))
    ahead_days = max([o for o in offsets if o >= 0], default=0)
    qs = milestoneAttentionQuerySet(today, ahead_days=ahead_days, overdue_days=overdue_days)
    results: list[ReminderCandidate] = []
    for milestone in qs:
        offset = offsetDays(milestone.date, today)
        if not _shouldRemind(offset, offsets, overdue_days):
            continue
        order = milestone.order
        results.append(
            ReminderCandidate(
                kind=OrderDateReminderLog.Kind.MILESTONE,
                order=order,
                milestone=milestone,
                target_date=milestone.date,
                offset_days=offset,
                event_type=Notification.EventType.MILESTONE_DUE,
                summary=buildMilestoneSummary(order, milestone, offset, milestone.date),
            )
        )
    return results


def _alreadySent(candidate: ReminderCandidate) -> bool:
    return OrderDateReminderLog.objects.filter(
        order_id=candidate.order.pk,
        milestone_id=candidate.milestone.pk if candidate.milestone else None,
        kind=candidate.kind,
        target_date=candidate.target_date,
        offset_days=candidate.offset_days,
    ).exists()


def sendDateReminders(today: date | None = None, dry_run: bool = False) -> dict:
    """扫描并发送日期提醒。返回统计摘要。"""
    if not getattr(settings, "REMINDER_ENABLED", True) and not dry_run:
        logger.info("date reminders skipped: REMINDER_ENABLED=0")
        return {"skipped": True, "created": 0, "candidates": 0}

    as_of = today or timezone.localdate()
    candidates = collectDeliveryReminders(as_of) + collectMilestoneReminders(as_of)
    created = 0
    skipped = 0
    preview = []

    for candidate in candidates:
        if _alreadySent(candidate):
            skipped += 1
            continue
        preview.append(
            {
                "kind": candidate.kind,
                "order_id": candidate.order.pk,
                "order_no": candidate.order.order_no,
                "milestone_id": candidate.milestone.pk if candidate.milestone else None,
                "target_date": candidate.target_date.isoformat(),
                "offset_days": candidate.offset_days,
                "summary": candidate.summary,
            }
        )
        if dry_run:
            continue
        with transaction.atomic():
            # 二次校验，避免并发重复
            if _alreadySent(candidate):
                skipped += 1
                continue
            notification = create_notification(
                order=candidate.order,
                stage=candidate.order.current_stage,
                event_type=candidate.event_type,
                actor=None,
                summary=candidate.summary,
                recipient=None,
            )
            OrderDateReminderLog.objects.create(
                order=candidate.order,
                milestone=candidate.milestone,
                kind=candidate.kind,
                target_date=candidate.target_date,
                offset_days=candidate.offset_days,
                notification=notification,
            )
            created += 1

    result = {
        "as_of": as_of.isoformat(),
        "candidates": len(candidates),
        "created": created if not dry_run else 0,
        "would_create": len(preview) if dry_run else created,
        "skipped_existing": skipped,
        "dry_run": dry_run,
        "items": preview if dry_run else [],
    }
    logger.info(
        "date reminders as_of=%s candidates=%s created=%s skipped=%s dry_run=%s",
        result["as_of"],
        result["candidates"],
        result["created"],
        result["skipped_existing"],
        dry_run,
    )
    return result


def parseRunAt(run_at: str) -> tuple[int, int]:
    text = (run_at or "09:00").strip()
    hour_s, minute_s = text.split(":", 1)
    hour = int(hour_s)
    minute = int(minute_s)
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"invalid REMINDER_RUN_AT: {run_at}")
    return hour, minute


def secondsUntilNextRun(now: datetime | None = None, run_at: str | None = None) -> int:
    current = now or timezone.localtime()
    hour, minute = parseRunAt(run_at or getattr(settings, "REMINDER_RUN_AT", "09:00"))
    target = current.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= current:
        target = target + timedelta(days=1)
    return max(1, int((target - current).total_seconds()))
