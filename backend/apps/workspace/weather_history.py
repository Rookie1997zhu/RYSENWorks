"""历史天气收集：Open-Meteo 历史接口 → WeatherDaily。

收集逻辑是“补缺口”：起点取库里最早一条没定稿的日期，否则最后一天的次日，库为空则取
系统里最早订单的日期（没有订单就从昨天开始）；终点是昨天。服务停几天后再启动会自己补齐，
首次运行就是一次历史回补。
"""

from __future__ import annotations

import logging
from datetime import date, timedelta

import httpx
from django.conf import settings
from django.db.models import Min
from django.utils import timezone

from apps.workspace.models import WeatherDaily
from apps.workspace.weather import weatherConfig, weatherLabel

logger = logging.getLogger(__name__)

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
DAILY_FIELDS = (
    "weather_code,temperature_2m_max,temperature_2m_min,temperature_2m_mean,"
    "relative_humidity_2m_mean,precipitation_sum,wind_speed_10m_max,wind_gusts_10m_max"
)
CHUNK_DAYS = 365  # 一次请求最多覆盖的天数（差值，即最多 366 个自然日）
SETTLE_DAYS = 6  # 再分析数据大约 5 天后定稿
LOCATION = "dongguan"


def _at(values, index):
    try:
        return values[index]
    except (TypeError, IndexError):
        return None


def fetchArchive(start: date, end: date) -> list[dict] | None:
    """取 [start, end] 每天的天气；任何失败返回 None，不向外抛。"""
    cfg = weatherConfig()
    params = {
        "latitude": cfg["lat"],
        "longitude": cfg["lon"],
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "daily": DAILY_FIELDS,
        "timezone": "Asia/Shanghai",
    }
    try:
        timeout = float(getattr(settings, "WEATHER_HISTORY_TIMEOUT_SECONDS", 20))
        with httpx.Client(timeout=timeout) as client:
            resp = client.get(ARCHIVE_URL, params=params)
            resp.raise_for_status()
            daily = (resp.json() or {}).get("daily") or {}
        days = daily.get("time") or []
        return [
            {
                "date": date.fromisoformat(day),
                "weather_code": _at(daily.get("weather_code"), i),
                "temp_max_c": _at(daily.get("temperature_2m_max"), i),
                "temp_min_c": _at(daily.get("temperature_2m_min"), i),
                "temp_mean_c": _at(daily.get("temperature_2m_mean"), i),
                "humidity_mean_pct": _at(daily.get("relative_humidity_2m_mean"), i),
                "precipitation_mm": _at(daily.get("precipitation_sum"), i),
                "wind_max_kmh": _at(daily.get("wind_speed_10m_max"), i),
                "wind_gust_max_kmh": _at(daily.get("wind_gusts_10m_max"), i),
            }
            for i, day in enumerate(days)
        ]
    except Exception as exc:
        logger.warning("weather archive fetch failed: %s", type(exc).__name__)
        return None


def upsertDays(rows: list[dict], *, today: date | None = None) -> int:
    today = today or timezone.localdate()
    settled_until = today - timedelta(days=SETTLE_DAYS)
    for row in rows:
        values = {k: v for k, v in row.items() if k != "date"}
        values["is_final"] = row["date"] <= settled_until
        WeatherDaily.objects.update_or_create(location=LOCATION, date=row["date"], defaults=values)
    return len(rows)


def _earliestOrderDate() -> date | None:
    from apps.orders.models import Order

    agg = Order.objects.aggregate(first_start=Min("start_date"), first_created=Min("created_at"))
    candidates = [agg["first_start"]]
    if agg["first_created"]:
        candidates.append(timezone.localdate(agg["first_created"]))
    candidates = [c for c in candidates if c]
    return min(candidates) if candidates else None


def _collectStart(yesterday: date) -> date:
    qs = WeatherDaily.objects.filter(location=LOCATION)
    unsettled = qs.filter(is_final=False).aggregate(first=Min("date"))["first"]
    if unsettled:
        return unsettled
    last = qs.order_by("-date").values_list("date", flat=True).first()
    if last:
        return last + timedelta(days=1)
    return _earliestOrderDate() or yesterday


def collectWeatherHistory(today: date | None = None) -> str:
    today = today or timezone.localdate()
    yesterday = today - timedelta(days=1)
    start = _collectStart(yesterday)
    if start > yesterday:
        return "已是最新"
    saved = 0
    cursor = start
    while cursor <= yesterday:
        chunk_end = min(cursor + timedelta(days=CHUNK_DAYS), yesterday)
        rows = fetchArchive(cursor, chunk_end)
        if rows is None:
            return f"获取失败，已保存 {saved} 天，下次继续（从 {cursor} 起）"
        saved += upsertDays(rows, today=today)
        cursor = chunk_end + timedelta(days=1)
    return f"已保存 {saved} 天（{start} ~ {yesterday}）"


def serializeDay(row: WeatherDaily | dict) -> dict:
    get = (lambda k: row[k]) if isinstance(row, dict) else (lambda k: getattr(row, k))
    code = get("weather_code")
    return {
        "date": get("date").isoformat(),
        "weather_code": code,
        "weather_label": weatherLabel(code) if code is not None else None,
        "temp_max_c": get("temp_max_c"),
        "temp_min_c": get("temp_min_c"),
        "temp_mean_c": get("temp_mean_c"),
        "humidity_mean_pct": get("humidity_mean_pct"),
        "precipitation_mm": get("precipitation_mm"),
        "wind_max_kmh": get("wind_max_kmh"),
        "wind_gust_max_kmh": get("wind_gust_max_kmh"),
    }


def getDay(day: date, *, today: date | None = None) -> dict | None:
    """读某一天的天气：先读库；过去的日子库里没有就取一次并存下；今天每次现取、不存。"""
    today = today or timezone.localdate()
    if day < today:
        row = WeatherDaily.objects.filter(location=LOCATION, date=day).first()
        if row:
            return serializeDay(row)
    rows = fetchArchive(day, day)
    if not rows:
        return None
    if day < today:
        upsertDays(rows, today=today)
        return serializeDay(WeatherDaily.objects.get(location=LOCATION, date=day))
    return serializeDay(rows[0])
