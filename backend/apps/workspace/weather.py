"""东莞天气：Open-Meteo 代理 + Django cache。"""

from __future__ import annotations

import logging
from datetime import date

import httpx
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

logger = logging.getLogger(__name__)

CACHE_KEY = "workspace:weather:dg:v2"
WEEKDAY_KEYS = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)

# WMO Weather interpretation codes → 简短中文标签（前端可再 i18n）
WEATHER_CODE_LABELS = {
    0: "晴",
    1: "大部晴朗",
    2: "多云",
    3: "阴",
    45: "雾",
    48: "雾凇",
    51: "小毛毛雨",
    53: "毛毛雨",
    55: "大毛毛雨",
    61: "小雨",
    63: "中雨",
    65: "大雨",
    71: "小雪",
    73: "中雪",
    75: "大雪",
    80: "阵雨",
    81: "强阵雨",
    82: "暴雨",
    95: "雷阵雨",
    96: "雷阵雨伴冰雹",
    99: "强雷暴伴冰雹",
}


def weatherConfig() -> dict:
    return {
        "lat": float(getattr(settings, "WEATHER_LAT", 23.02)),
        "lon": float(getattr(settings, "WEATHER_LON", 113.75)),
        "city": getattr(settings, "WEATHER_CITY", "东莞"),
        "cache_seconds": int(getattr(settings, "WEATHER_CACHE_SECONDS", 1800)),
        "timeout": float(getattr(settings, "WEATHER_TIMEOUT_SECONDS", 3)),
    }


def weekdayKey(day: date) -> str:
    return WEEKDAY_KEYS[day.weekday()]


def weatherLabel(code) -> str:
    try:
        code_int = int(code)
    except (TypeError, ValueError):
        return "未知"
    return WEATHER_CODE_LABELS.get(code_int, "未知")


def _basePayload(today: date, cfg: dict, *, available: bool) -> dict:
    return {
        "as_of": today.isoformat(),
        "weekday": weekdayKey(today),
        "city": cfg["city"],
        "available": available,
        "temperature_c": None,
        "weather_code": None,
        "weather_label": None,
        "humidity_pct": None,
        "temp_min_c": None,
        "temp_max_c": None,
        "forecast": [],
    }


def _at(values, index):
    try:
        return values[index]
    except (TypeError, IndexError):
        return None


def _dailyPart(daily: dict) -> dict:
    """今日最高/最低，以及接下来两天（明天、后天）的天气。"""
    days = daily.get("time") or []
    codes = daily.get("weather_code") or []
    highs = daily.get("temperature_2m_max") or []
    lows = daily.get("temperature_2m_min") or []
    forecast = [
        {
            "date": days[i],
            "weather_code": _at(codes, i),
            "weather_label": weatherLabel(_at(codes, i)),
            "temperature_max_c": _at(highs, i),
        }
        for i in (1, 2)
        if i < len(days)
    ]
    return {"temp_min_c": _at(lows, 0), "temp_max_c": _at(highs, 0), "forecast": forecast}


def fetchDongguanWeather(*, today: date | None = None, force_refresh: bool = False) -> dict:
    today = today or timezone.localdate()
    cfg = weatherConfig()
    if not force_refresh:
        cached = cache.get(CACHE_KEY)
        if isinstance(cached, dict) and cached.get("as_of") == today.isoformat():
            return cached

    payload = _basePayload(today, cfg, available=False)
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": cfg["lat"],
        "longitude": cfg["lon"],
        "current": "temperature_2m,weather_code,relative_humidity_2m",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min",
        "forecast_days": 3,
        "timezone": "Asia/Shanghai",
    }
    try:
        with httpx.Client(timeout=cfg["timeout"]) as client:
            resp = client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()
        current = data.get("current") or {}
        temp = current.get("temperature_2m")
        code = current.get("weather_code")
        payload.update(
            {
                "available": True,
                "temperature_c": temp,
                "weather_code": code,
                "weather_label": weatherLabel(code),
                "humidity_pct": current.get("relative_humidity_2m"),
                **_dailyPart(data.get("daily") or {}),
            }
        )
        cache.set(CACHE_KEY, payload, cfg["cache_seconds"])
    except Exception as exc:
        logger.warning("workspace weather fetch failed: %s", exc)
        # 失败不写缓存，便于下次重试；仍返回日期星期
    return payload
