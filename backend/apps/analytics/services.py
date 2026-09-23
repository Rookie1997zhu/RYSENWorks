import logging
import re
from collections import defaultdict
from datetime import datetime, time, timedelta

from django.db import transaction
from django.db.models import Count, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.analytics.models import BehaviorDailyStat, BehaviorEvent

logger = logging.getLogger(__name__)

EventType = BehaviorEvent.EventType
Dimension = BehaviorDailyStat.Dimension

ERROR_TYPES = (EventType.ERROR, EventType.SERVER_ERROR)
API_TYPES = (EventType.API, EventType.SERVER_SLOW, EventType.SERVER_ERROR)
PURGE_BATCH_SIZE = 5000
RAGE_KEY_SEPARATOR = " · "

_ID_SEGMENT = re.compile(r"/\d+(?=/|$)")

OVERVIEW_METRICS = (
    "events",
    "users",
    "sessions",
    "pageviews",
    "actions",
    "searches",
    "errors",
    "api_issues",
    "server_slow",
    "server_errors",
    "rage_clicks",
    "page_stay",
)


def normalizeApiPath(path: str) -> str:
    return _ID_SEGMENT.sub("/:id", (path or "").split("?", 1)[0])


def _normalizeSearchKeyword(value: str) -> str:
    return " ".join((value or "").split()).lower()


def recordClientEvents(user, session_key: str, client: str, events: list[dict]) -> int:
    """Persist a validated client batch; identity always comes from the authenticated user."""
    now = timezone.now()
    rows = []
    for event in events:
        target = event.get("target") or ""
        if event["type"] == EventType.SEARCH:
            target = _normalizeSearchKeyword(target)
            if not target:
                continue
        rows.append(
            BehaviorEvent(
                user=user,
                role=getattr(user, "role", "") or "",
                session_key=session_key or "",
                event_type=event["type"],
                route=event.get("route") or "",
                target=target[:255],
                duration_ms=event.get("duration_ms"),
                status_code=event.get("status_code"),
                meta=event.get("meta") or {},
                client=client,
                created_at=now,
            )
        )
    BehaviorEvent.objects.bulk_create(rows)
    return len(rows)


def recordServerEvent(*, request, event_type: str, duration_ms: int, status_code: int, meta: dict) -> None:
    user = getattr(request, "user", None)
    if user is not None and not user.is_authenticated:
        user = None
    BehaviorEvent.objects.create(
        user=user,
        role=getattr(user, "role", "") if user else "",
        event_type=event_type,
        route=normalizeApiPath(request.path)[:255],
        target=f"{request.method} {normalizeApiPath(request.path)}"[:255],
        duration_ms=duration_ms,
        status_code=status_code,
        meta=meta,
        client=BehaviorEvent.Client.SERVER,
    )


def dayBounds(day):
    start = timezone.make_aware(datetime.combine(day, time.min))
    return start, start + timedelta(days=1)


def _eventsOfDay(day):
    start, end = dayBounds(day)
    return BehaviorEvent.objects.filter(created_at__gte=start, created_at__lt=end)


def _grouped(qs, key_field, error_filter=None):
    annotations = {
        "count": Count("id"),
        "user_count": Count("user", distinct=True),
        "duration_sum": Coalesce(Sum("duration_ms"), 0),
        "duration_count": Count("duration_ms"),
    }
    if error_filter is not None:
        annotations["error_count"] = Count("id", filter=error_filter)
    return qs.values(key_field).annotate(**annotations)


def _row(day, dimension, key, **values):
    return {
        "date": day,
        "dimension": dimension,
        "key": str(key or "")[:255],
        "count": int(values.get("count") or 0),
        "user_count": int(values.get("user_count") or 0),
        "error_count": int(values.get("error_count") or 0),
        "duration_sum": int(values.get("duration_sum") or 0),
        "duration_count": int(values.get("duration_count") or 0),
    }


def _overviewRows(day, qs):
    agg = qs.aggregate(
        events=Count("id"),
        users=Count("user", distinct=True),
        sessions=Count("session_key", distinct=True, filter=~Q(session_key="")),
        pageviews=Count("id", filter=Q(event_type=EventType.PAGEVIEW)),
        actions=Count("id", filter=Q(event_type=EventType.ACTION)),
        searches=Count("id", filter=Q(event_type=EventType.SEARCH)),
        errors=Count("id", filter=Q(event_type__in=ERROR_TYPES)),
        api_issues=Count("id", filter=Q(event_type=EventType.API)),
        server_slow=Count("id", filter=Q(event_type=EventType.SERVER_SLOW)),
        server_errors=Count("id", filter=Q(event_type=EventType.SERVER_ERROR)),
        rage_clicks=Count("id", filter=Q(event_type=EventType.RAGE_CLICK)),
        stay_sum=Coalesce(Sum("duration_ms", filter=Q(event_type=EventType.PAGE_STAY)), 0),
        stay_count=Count("duration_ms", filter=Q(event_type=EventType.PAGE_STAY)),
    )
    rows = [
        _row(day, Dimension.OVERVIEW, metric, count=agg[metric])
        for metric in OVERVIEW_METRICS
        if metric != "page_stay"
    ]
    rows.append(
        _row(
            day,
            Dimension.OVERVIEW,
            "page_stay",
            count=agg["stay_count"],
            duration_sum=agg["stay_sum"],
            duration_count=agg["stay_count"],
        )
    )
    return rows


def _pageRows(day, qs):
    merged = defaultdict(dict)
    for item in _grouped(qs.filter(event_type=EventType.PAGEVIEW), "route"):
        merged[item["route"]].update(count=item["count"], user_count=item["user_count"])
    for item in _grouped(qs.filter(event_type=EventType.PAGE_STAY), "route"):
        merged[item["route"]].update(
            duration_sum=item["duration_sum"], duration_count=item["duration_count"]
        )
    return [_row(day, Dimension.PAGE, route, **values) for route, values in merged.items()]


def _simpleRows(day, qs, dimension, event_types, key_field="target", error_filter=None):
    rows = []
    for item in _grouped(qs.filter(event_type__in=event_types), key_field, error_filter):
        rows.append(_row(day, dimension, item[key_field], **item))
    return rows


def _rageRows(day, qs):
    grouped = (
        qs.filter(event_type=EventType.RAGE_CLICK)
        .values("route", "target")
        .annotate(count=Count("id"), user_count=Count("user", distinct=True))
    )
    return [
        _row(day, Dimension.RAGE_CLICK, f"{item['route']}{RAGE_KEY_SEPARATOR}{item['target']}", **item)
        for item in grouped
    ]


def _userRows(day, qs):
    grouped = (
        qs.exclude(user__isnull=True)
        .values("user")
        .annotate(
            count=Count("id"),
            error_count=Count("id", filter=Q(event_type__in=ERROR_TYPES)),
            duration_sum=Coalesce(Sum("duration_ms", filter=Q(event_type=EventType.PAGE_STAY)), 0),
            duration_count=Count("duration_ms", filter=Q(event_type=EventType.PAGE_STAY)),
        )
    )
    return [_row(day, Dimension.USER, item["user"], user_count=1, **item) for item in grouped]


def computeDayStats(day) -> list[dict]:
    """Aggregate one local day of raw events into stat rows (not saved)."""
    qs = _eventsOfDay(day)
    api_error = Q(status_code__gte=400) | Q(status_code=0) | Q(event_type=EventType.SERVER_ERROR)
    rows = []
    rows += _overviewRows(day, qs)
    rows += _pageRows(day, qs)
    rows += _simpleRows(day, qs, Dimension.ACTION, [EventType.ACTION])
    rows += _simpleRows(day, qs, Dimension.SEARCH, [EventType.SEARCH])
    rows += _simpleRows(day, qs, Dimension.API, API_TYPES, error_filter=api_error)
    rows += _simpleRows(day, qs, Dimension.ERROR, ERROR_TYPES)
    rows += _rageRows(day, qs)
    rows += _userRows(day, qs)
    rows += _simpleRows(
        day,
        qs.exclude(client=BehaviorEvent.Client.SERVER),
        Dimension.CLIENT,
        EventType.values,
        key_field="client",
    )
    return _mergeDuplicateKeys(rows)


def _mergeDuplicateKeys(rows):
    """Keys are truncated to 255 chars, so distinct raw keys may collide on the unique constraint."""
    merged = {}
    for row in rows:
        slot = (row["dimension"], row["key"])
        if slot not in merged:
            merged[slot] = row
            continue
        target = merged[slot]
        for field in ("count", "user_count", "error_count", "duration_sum", "duration_count"):
            target[field] += row[field]
    return list(merged.values())


def rollupDay(day) -> int:
    """Replace the stored stats of a day; safe to run repeatedly."""
    rows = computeDayStats(day)
    with transaction.atomic():
        BehaviorDailyStat.objects.filter(date=day).delete()
        BehaviorDailyStat.objects.bulk_create([BehaviorDailyStat(**row) for row in rows])
    logger.info("analytics rollup day=%s rows=%s", day, len(rows))
    return len(rows)


def rollupRecentDays(days: int = 7) -> dict:
    """Roll up yesterday and back-fill earlier days that have no overview rows yet."""
    today = timezone.localdate()
    targets = [today - timedelta(days=offset) for offset in range(1, days + 1)]
    existing = set(
        BehaviorDailyStat.objects.filter(
            dimension=Dimension.OVERVIEW, date__in=targets
        ).values_list("date", flat=True)
    )
    yesterday = today - timedelta(days=1)
    rolled = []
    for day in targets:
        if day == yesterday or day not in existing:
            rollupDay(day)
            rolled.append(day.isoformat())
    return {"rolled": rolled}


def purgeEventsOlderThan(days: int) -> int:
    cutoff = timezone.now() - timedelta(days=days)
    total = 0
    while True:
        ids = list(
            BehaviorEvent.objects.filter(created_at__lt=cutoff).values_list("id", flat=True)[
                :PURGE_BATCH_SIZE
            ]
        )
        if not ids:
            break
        deleted, _ = BehaviorEvent.objects.filter(id__in=ids).delete()
        total += deleted
    if total:
        logger.info("analytics purge cutoff=%s deleted=%s", cutoff.isoformat(), total)
    return total


def _rangeDates(days: int):
    today = timezone.localdate()
    return [today - timedelta(days=offset) for offset in range(days - 1, -1, -1)]


def statsForRange(days: int, dimension: str) -> list[dict]:
    """Stored stats for past days plus live stats for today (and yesterday if not rolled up)."""
    dates = _rangeDates(days)
    today = dates[-1]
    yesterday = today - timedelta(days=1)
    stored = list(
        BehaviorDailyStat.objects.filter(
            dimension=dimension, date__gte=dates[0], date__lt=today
        ).values("date", "dimension", "key", "count", "user_count", "error_count", "duration_sum", "duration_count")
    )
    live_days = [today]
    if yesterday in dates and not BehaviorDailyStat.objects.filter(
        dimension=Dimension.OVERVIEW, date=yesterday
    ).exists():
        live_days.append(yesterday)
        stored = [row for row in stored if row["date"] != yesterday]
    for day in live_days:
        stored += [row for row in computeDayStats(day) if row["dimension"] == dimension]
    return stored


def overviewForRange(days: int) -> dict:
    dates = _rangeDates(days)
    rows = statsForRange(days, Dimension.OVERVIEW)
    by_date = {day: {metric: 0 for metric in OVERVIEW_METRICS} for day in dates}
    stay_by_date = {day: [0, 0] for day in dates}
    for row in rows:
        bucket = by_date.get(row["date"])
        if bucket is None:
            continue
        bucket[row["key"]] = row["count"]
        if row["key"] == "page_stay":
            stay_by_date[row["date"]] = [row["duration_sum"], row["duration_count"]]

    trend = []
    totals = {metric: 0 for metric in OVERVIEW_METRICS}
    stay_total = [0, 0]
    for day in dates:
        metrics = dict(by_date[day])
        stay_sum, stay_count = stay_by_date[day]
        metrics["avg_stay_ms"] = int(stay_sum / stay_count) if stay_count else 0
        trend.append({"date": day.isoformat(), **metrics})
        for metric in OVERVIEW_METRICS:
            totals[metric] += by_date[day][metric]
        stay_total[0] += stay_sum
        stay_total[1] += stay_count
    totals["avg_stay_ms"] = int(stay_total[0] / stay_total[1]) if stay_total[1] else 0

    start, _ = dayBounds(dates[0])
    range_users = (
        BehaviorEvent.objects.filter(created_at__gte=start, user__isnull=False)
        .values("user")
        .distinct()
        .count()
    )
    return {
        "today": trend[-1],
        "trend": trend,
        "totals": totals,
        "range_active_users": range_users,
    }


def rankingForRange(days: int, dimension: str, sort: str = "count", limit: int = 20) -> list[dict]:
    merged = {}
    for row in statsForRange(days, dimension):
        item = merged.setdefault(
            row["key"],
            {"key": row["key"], "count": 0, "user_count": 0, "error_count": 0, "duration_sum": 0, "duration_count": 0},
        )
        for field in ("count", "user_count", "error_count", "duration_sum", "duration_count"):
            item[field] += row[field]
    items = []
    for item in merged.values():
        duration_count = item.pop("duration_count")
        duration_sum = item.pop("duration_sum")
        item["avg_duration_ms"] = int(duration_sum / duration_count) if duration_count else 0
        items.append(item)
    items.sort(key=lambda entry: (entry.get(sort) or 0, entry["count"]), reverse=True)
    return items[:limit]
