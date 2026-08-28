import logging
from datetime import datetime

import httpx
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from apps.calendar_events.models import CalendarHoliday, HolidaySyncState

logger = logging.getLogger(__name__)

HOLIDAY_CN_URL_TEMPLATE = "https://cdn.jsdelivr.net/gh/NateScarlet/holiday-cn@master/{year}.json"
SYNC_LOCK_TTL = 120
SYNC_COOLDOWN_SECONDS = 3600
SYNC_FAIL_COOLDOWN_SECONDS = 600


def holiday_cn_url(year: int) -> str:
    return HOLIDAY_CN_URL_TEMPLATE.format(year=year)


def _lock_key(year: int) -> str:
    return f"calendar_holiday_sync_lock:{year}"


def _cooldown_key(year: int) -> str:
    return f"calendar_holiday_sync_cooldown:{year}"


def fetch_holiday_cn_year(year: int) -> dict:
    url = holiday_cn_url(year)
    timeout = 15
    with httpx.Client(timeout=timeout) as client:
        response = client.get(url)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict):
        raise ValueError("invalid holiday payload")
    if int(payload.get("year", 0)) != year:
        raise ValueError(f"holiday payload year mismatch: expected {year}")
    days = payload.get("days")
    if not isinstance(days, list):
        raise ValueError("holiday payload missing days")
    return {"url": url, "days": days}


def _parse_day_entry(entry: dict) -> tuple | None:
    if not isinstance(entry, dict):
        return None
    date_str = entry.get("date")
    name = (entry.get("name") or "").strip()
    if not date_str or not name:
        return None
    try:
        date_val = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return None
    is_off = entry.get("isOffDay")
    day_type = CalendarHoliday.DayType.OFF if is_off else CalendarHoliday.DayType.WORKDAY
    source_key = f"{date_str}:{name}:{day_type}"
    return date_val, name, day_type, source_key


@transaction.atomic
def upsert_auto_holidays(year: int, days: list, source_url: str) -> dict:
    created = updated = skipped = 0
    now = timezone.now()
    sync_state, _ = HolidaySyncState.objects.select_for_update().get_or_create(year=year)
    sync_state.last_synced_at = now
    sync_state.source_url = source_url

    for entry in days:
        parsed = _parse_day_entry(entry)
        if parsed is None:
            continue
        date_val, name, day_type, source_key = parsed
        existing = CalendarHoliday.objects.filter(date=date_val).first()
        if existing and (existing.is_admin_override or existing.source == CalendarHoliday.Source.MANUAL):
            skipped += 1
            continue
        if existing:
            changed = False
            if existing.name != name:
                existing.name = name
                changed = True
            if existing.day_type != day_type:
                existing.day_type = day_type
                changed = True
            if existing.source_key != source_key:
                existing.source_key = source_key
                changed = True
            if existing.is_hidden:
                existing.is_hidden = False
                changed = True
            if existing.source != CalendarHoliday.Source.AUTO:
                existing.source = CalendarHoliday.Source.AUTO
                changed = True
            if changed:
                existing.save()
                updated += 1
            else:
                skipped += 1
        else:
            CalendarHoliday.objects.create(
                date=date_val,
                name=name,
                day_type=day_type,
                source=CalendarHoliday.Source.AUTO,
                source_key=source_key,
            )
            created += 1

    sync_state.last_success_at = now
    sync_state.last_error = ""
    sync_state.save()
    return {"created": created, "updated": updated, "skipped": skipped}


def sync_year(year: int, *, force: bool = False) -> dict:
    if not force and cache.get(_cooldown_key(year)):
        state = HolidaySyncState.objects.filter(year=year).first()
        return {
            "skipped": True,
            "reason": "cooldown",
            "last_success_at": state.last_success_at.isoformat() if state and state.last_success_at else None,
        }

    lock_key = _lock_key(year)
    if not cache.add(lock_key, "1", SYNC_LOCK_TTL):
        return {"skipped": True, "reason": "locked"}

    try:
        payload = fetch_holiday_cn_year(year)
        result = upsert_auto_holidays(year, payload["days"], payload["url"])
        cache.set(_cooldown_key(year), "1", SYNC_COOLDOWN_SECONDS)
        result["skipped"] = False
        return result
    except Exception as exc:
        logger.exception("holiday sync failed year=%s", year)
        HolidaySyncState.objects.update_or_create(
            year=year,
            defaults={
                "last_synced_at": timezone.now(),
                "last_error": str(exc)[:480],
            },
        )
        cache.set(_cooldown_key(year), "1", SYNC_FAIL_COOLDOWN_SECONDS)
        raise
    finally:
        cache.delete(lock_key)


def ensure_years_synced(years: set[int]) -> None:
    for year in sorted(years):
        state = HolidaySyncState.objects.filter(year=year).first()
        if state and state.last_success_at:
            continue
        if CalendarHoliday.objects.filter(date__year=year, source=CalendarHoliday.Source.AUTO).exists():
            continue
        try:
            sync_year(year, force=False)
        except Exception:
            logger.warning("auto holiday sync deferred for year=%s", year)
