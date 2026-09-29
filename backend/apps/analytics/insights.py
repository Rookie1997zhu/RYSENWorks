"""Admin analytics that are not part of the daily rollup: stage dwell, staff activity, approvals."""

from collections import defaultdict
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import Avg, Count, F, Max
from django.utils import timezone

from apps.analytics.models import BehaviorEvent
from apps.analytics.services import _rangeDates, dayBounds, statsForRange
from apps.approvals.models import ApprovalRequest
from apps.orders.models import Order, OrderStageTransition

User = get_user_model()

DWELL_STAGES = [
    Order.Stage.ORDER,
    Order.Stage.PURCHASE,
    Order.Stage.WAREHOUSE,
    Order.Stage.PRODUCTION,
    Order.Stage.SHIPPING,
]


def _days(seconds: float) -> float:
    return round(seconds / 86400, 2)


def _percentile(values: list[float], ratio: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return _days(ordered[0])
    rank = (len(ordered) - 1) * ratio
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    blended = ordered[low] * (1 - (rank - low)) + ordered[high] * (rank - low)
    return _days(blended)


def orderStageInsights(days: int) -> dict:
    """Completed stays are only the gap between two recorded transitions.

    Time before the first transition (pre-feature history) is not a stay.
    A completed stay counts when its ending transition falls inside the window.
    The open stay of the current stage is reported separately and is not limited by days.
    """
    window_start = timezone.now() - timedelta(days=days)
    transitions = OrderStageTransition.objects.order_by("order_id", "created_at", "id").values(
        "order_id", "to_stage", "created_at"
    )
    by_order = defaultdict(list)
    for row in transitions:
        by_order[row["order_id"]].append(row)

    completed = {stage: [] for stage in DWELL_STAGES}
    current_order_ids = []
    current_meta = {}
    for order_id, rows in by_order.items():
        for previous, nxt in zip(rows, rows[1:]):
            stage = previous["to_stage"]
            if stage not in completed:
                continue
            if nxt["created_at"] < window_start:
                continue
            completed[stage].append((nxt["created_at"] - previous["created_at"]).total_seconds())
        last = rows[-1]
        if last["to_stage"] in completed:
            current_order_ids.append(order_id)
            current_meta[order_id] = last

    orders = {
        order.id: order
        for order in Order.objects.filter(id__in=current_order_ids, current_stage__in=DWELL_STAGES).select_related(
            "customer"
        )
    }
    now = timezone.now()
    current_counts = {stage: 0 for stage in DWELL_STAGES}
    longest = []
    for order_id, order in orders.items():
        last = current_meta.get(order_id)
        if last is None or last["to_stage"] != order.current_stage:
            continue
        current_counts[order.current_stage] += 1
        stayed = (now - last["created_at"]).total_seconds()
        longest.append(
            {
                "order_id": order.id,
                "order_no": order.order_no,
                "customer_name": order.customer.display_name if order.customer_id else "",
                "stage": order.current_stage,
                "days": _days(stayed),
            }
        )
    longest.sort(key=lambda item: item["days"], reverse=True)

    stages = []
    for stage in DWELL_STAGES:
        samples = completed[stage]
        count = len(samples)
        stages.append(
            {
                "stage": stage,
                "count": count,
                "avg_days": _days(sum(samples) / count) if count else None,
                "median_days": _percentile(samples, 0.5),
                "p90_days": _percentile(samples, 0.9),
                "current_count": current_counts[stage],
            }
        )
    return {"stages": stages, "longest_current": longest[:10]}


def _display_name(user) -> str:
    name = (user.first_name or "").strip()
    return name or user.username


def userActivity(days: int) -> dict:
    """Every active non-customer account, including people with zero activity.

    Active days come from the user-dimension daily stats. Page views and actions
    are counted from raw events, because that daily stat mixes every event type.
    """
    users = list(
        User.objects.filter(is_active=True)
        .exclude(role=User.Role.CUSTOMER)
        .order_by("username")
        .only("id", "username", "first_name")
    )
    user_ids = [user.id for user in users]
    dates = _rangeDates(days)
    start, _ = dayBounds(dates[0])
    active_days = defaultdict(set)
    for row in statsForRange(days, "user"):
        key = str(row["key"])
        if key.isdigit():
            active_days[int(key)].add(row["date"])

    pageviews = {}
    actions = {}
    last_active = {}
    if user_ids:
        base = BehaviorEvent.objects.filter(created_at__gte=start, user_id__in=user_ids)
        pageviews = {
            row["user"]: row["count"]
            for row in base.filter(event_type=BehaviorEvent.EventType.PAGEVIEW)
            .values("user")
            .annotate(count=Count("id"))
        }
        actions = {
            row["user"]: row["count"]
            for row in base.filter(event_type=BehaviorEvent.EventType.ACTION).values("user").annotate(count=Count("id"))
        }
        last_active = {
            row["user"]: row["last"]
            for row in base.values("user").annotate(last=Max("created_at"))
        }

    items = []
    for user in users:
        last = last_active.get(user.id)
        items.append(
            {
                "user_id": user.id,
                "username": user.username,
                "display_name": _display_name(user),
                "active_days": len(active_days.get(user.id, ())),
                "pageviews": pageviews.get(user.id, 0),
                "actions": actions.get(user.id, 0),
                "last_active_at": last.isoformat() if last else None,
            }
        )
    return {"items": items}


def approvalInsights(days: int) -> dict:
    window_start = timezone.now() - timedelta(days=days)
    created = ApprovalRequest.objects.filter(created_at__gte=window_start)
    by_type_status = [
        {"form_type": row["form_type"], "status": row["status"], "count": row["count"]}
        for row in created.values("form_type", "status").annotate(count=Count("id")).order_by("form_type", "status")
    ]
    decided = created.exclude(decided_at__isnull=True)
    average = decided.aggregate(value=Avg(F("decided_at") - F("created_at")))["value"]
    pending = ApprovalRequest.objects.filter(status=ApprovalRequest.Status.PENDING)
    oldest = pending.order_by("created_at", "id").values_list("created_at", flat=True).first()
    return {
        "by_type_status": by_type_status,
        "avg_decision_seconds": int(average.total_seconds()) if average else None,
        "pending_count": pending.count(),
        "oldest_pending_at": oldest.isoformat() if oldest else None,
    }
