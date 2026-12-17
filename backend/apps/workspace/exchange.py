"""中韩汇率（人民币兑韩元）：exchangerate.host 代理 + Django cache。

- 每天只向外取一次（当天缓存，次日第一次访问时刷新）。免费版每月只有 100 次额度，
  每天用 2 次（今天 + 前一天，用来算涨跌）。
- 免费版只能以 USD 为基准，所以取 USDCNY、USDKRW，再换算 1 元 = ? 韩元。
- 取失败时返回最后一次成功的值并标 stale；从没成功过才是 available=false。
  失败后 30 分钟内不再重试，避免把额度烧光。
- 密钥只从环境变量 EXCHANGE_API_KEY 读取，不进代码、不进仓库。
"""

from __future__ import annotations

import logging
import time
from datetime import date, datetime, timedelta, timezone as dt_timezone

import httpx
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

logger = logging.getLogger(__name__)
# httpx 默认会把完整请求地址写进 INFO 日志，而密钥就在地址的查询参数里，必须压住
logging.getLogger("httpx").setLevel(logging.WARNING)

CACHE_KEY = "workspace:fx:cnykrw:v2"
LAST_GOOD_KEY = "workspace:fx:cnykrw:v2:last"
FAIL_KEY = "workspace:fx:cnykrw:v2:fail"
BASE_URL = "https://api.exchangerate.host"
BURST_PAUSE_SECONDS = 1.2


def exchangeConfig() -> dict:
    return {
        "api_key": (getattr(settings, "EXCHANGE_API_KEY", "") or "").strip(),
        "timeout": float(getattr(settings, "EXCHANGE_TIMEOUT_SECONDS", 5)),
        "retry_seconds": int(getattr(settings, "EXCHANGE_RETRY_SECONDS", 1800)),
    }


def _fetchQuotes(client: httpx.Client, path: str, params: dict) -> dict:
    resp = client.get(f"{BASE_URL}/{path}", params=params)
    resp.raise_for_status()
    data = resp.json()
    if not data.get("success"):
        # 不把完整返回写进日志（里面可能带请求参数）
        raise RuntimeError(f"exchangerate.host error: {(data.get('error') or {}).get('info', 'unknown')}")
    quotes = data["quotes"]
    return {"timestamp": data.get("timestamp"), "krw_per_cny": float(quotes["USDKRW"]) / float(quotes["USDCNY"])}


def _unavailable() -> dict:
    last = cache.get(LAST_GOOD_KEY)
    if isinstance(last, dict):
        return {**last, "stale": True}
    return {"available": False, "stale": False}


def fetchCnyKrw(*, today: date | None = None, force_refresh: bool = False) -> dict:
    today = today or timezone.localdate()
    if not force_refresh:
        cached = cache.get(CACHE_KEY)
        if isinstance(cached, dict) and cached.get("fetched_on") == today.isoformat():
            return cached
        if cache.get(FAIL_KEY):
            return _unavailable()

    cfg = exchangeConfig()
    if not cfg["api_key"]:
        logger.warning("workspace exchange rate: EXCHANGE_API_KEY is not set")
        return _unavailable()

    base_params = {"access_key": cfg["api_key"], "currencies": "CNY,KRW"}
    try:
        with httpx.Client(timeout=cfg["timeout"]) as client:
            now = _fetchQuotes(client, "live", base_params)
            # 接口有突发限流：连续两次请求间隔不到 1 秒会 429（Retry-After: 1）
            time.sleep(BURST_PAUSE_SECONDS)
            yesterday = _fetchQuotes(
                client, "historical", {**base_params, "date": (today - timedelta(days=1)).isoformat()}
            )
        rate = now["krw_per_cny"]
        rate_date = (
            datetime.fromtimestamp(now["timestamp"], tz=dt_timezone.utc).astimezone(timezone.get_current_timezone()).date()
            if now["timestamp"]
            else today
        )
        payload = {
            "available": True,
            "stale": False,
            "cny_to_krw": round(rate, 2),
            "change": round(rate - yesterday["krw_per_cny"], 2),
            "krw1000_to_cny": round(1000 / rate, 2),
            "rate_date": rate_date.isoformat(),
            "fetched_on": today.isoformat(),
        }
        cache.set(CACHE_KEY, payload, 24 * 3600)
        cache.set(LAST_GOOD_KEY, payload, None)
        cache.delete(FAIL_KEY)
        return payload
    except Exception as exc:
        # 只记错误类型和信息，不记带密钥的请求地址
        logger.warning("workspace exchange rate fetch failed: %s", type(exc).__name__)
        cache.set(FAIL_KEY, True, cfg["retry_seconds"])
    return _unavailable()
