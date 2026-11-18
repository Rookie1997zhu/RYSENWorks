"""uniPush 2.0（个推 Getui V2）服务端推送。"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from typing import Any

import requests
from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

AUTH_CACHE_KEY = "unipush:auth_token"
# 个推 token 有效约 1 天；提前刷新
AUTH_TTL_SECONDS = 20 * 60 * 60


def unipushConfigured() -> bool:
    if not getattr(settings, "UNIPUSH_ENABLED", False):
        return False
    return bool(
        getattr(settings, "UNIPUSH_APPID", "")
        and getattr(settings, "UNIPUSH_APPKEY", "")
        and getattr(settings, "UNIPUSH_MASTER_SECRET", "")
    )


def _timeout() -> int:
    return int(getattr(settings, "UNIPUSH_TIMEOUT", 8) or 8)


def _authToken() -> str | None:
    cached = cache.get(AUTH_CACHE_KEY)
    if cached:
        return cached

    app_id = settings.UNIPUSH_APPID
    app_key = settings.UNIPUSH_APPKEY
    master_secret = settings.UNIPUSH_MASTER_SECRET
    timestamp = str(int(time.time() * 1000))
    sign = hashlib.sha256(f"{app_key}{timestamp}{master_secret}".encode("utf-8")).hexdigest()
    url = f"https://restapi.getui.com/v2/{app_id}/auth"
    try:
        resp = requests.post(
            url,
            json={"sign": sign, "timestamp": timestamp, "appkey": app_key},
            timeout=_timeout(),
        )
        data = resp.json() if resp.content else {}
    except Exception:
        logger.exception("unipush auth request failed")
        return None

    if resp.status_code >= 400 or str(data.get("code")) not in ("0", "200"):
        logger.warning("unipush auth failed status=%s body=%s", resp.status_code, data)
        return None

    token = (data.get("data") or {}).get("token")
    if not token:
        logger.warning("unipush auth missing token body=%s", data)
        return None
    cache.set(AUTH_CACHE_KEY, token, AUTH_TTL_SECONDS)
    return token


def send_unicast_notification(
    *,
    client_id: str,
    title: str,
    body: str,
    payload: dict[str, Any],
) -> tuple[bool, str]:
    """向单个 client_id 发通知。返回 (ok, error_code)。"""
    if not unipushConfigured():
        return False, "UNIPUSH_DISABLED"
    token = _authToken()
    if not token:
        return False, "UNIPUSH_AUTH_FAILED"

    app_id = settings.UNIPUSH_APPID
    url = f"https://restapi.getui.com/v2/{app_id}/push/single/cid"
    # intent / transmission：Android 通知栏 + 透传 payload
    request_body = {
        "request_id": f"erp-{int(time.time() * 1000)}-{client_id[-8:]}",
        "audience": {"cid": [client_id]},
        "push_message": {
            "notification": {
                "title": title[:50] if title else "Easy ERP",
                "body": body[:256] if body else "",
                "click_type": "payload",
                "payload": json.dumps(payload, ensure_ascii=False),
            }
        },
    }
    try:
        resp = requests.post(
            url,
            json=request_body,
            headers={"token": token},
            timeout=_timeout(),
        )
        data = resp.json() if resp.content else {}
    except Exception as exc:
        logger.warning("unipush push request failed client_id=%s err=%s", client_id, exc)
        return False, "UNIPUSH_NETWORK"

    code = str(data.get("code", ""))
    if resp.status_code < 400 and code in ("0", "200"):
        return True, ""

    # 常见无效 cid
    err = code or str(resp.status_code)
    logger.warning("unipush push failed client_id=%s code=%s body=%s", client_id, err, data)
    return False, err
