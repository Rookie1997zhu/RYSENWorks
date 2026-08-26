"""微信小程序登录：jscode2session 与 bind_ticket。"""

from __future__ import annotations

import json
import logging
import secrets
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

JSCODE2SESSION_URL = "https://api.weixin.qq.com/sns/jscode2session"
BIND_TICKET_TTL_SECONDS = 300
BIND_TICKET_PREFIX = "wechat_bind:"


class WechatApiError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


def exchange_code_for_session(code: str) -> dict:
    """用 wx.login code 换取 openid（及可选 unionid）。不下发 session_key。"""
    appid = getattr(settings, "WECHAT_MINI_APPID", "") or ""
    secret = getattr(settings, "WECHAT_MINI_SECRET", "") or ""
    if not appid or not secret:
        raise WechatApiError("WECHAT_NOT_CONFIGURED", "微信小程序未配置 AppID/Secret")

    query = urllib.parse.urlencode(
        {
            "appid": appid,
            "secret": secret,
            "js_code": code,
            "grant_type": "authorization_code",
        }
    )
    url = f"{JSCODE2SESSION_URL}?{query}"
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.URLError as exc:
        logger.exception("wechat jscode2session network error")
        raise WechatApiError("WECHAT_NETWORK_ERROR", "微信接口网络异常") from exc

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        logger.error("wechat jscode2session invalid json: %s", raw[:200])
        raise WechatApiError("WECHAT_BAD_RESPONSE", "微信接口返回异常") from exc

    errcode = data.get("errcode", 0)
    if errcode:
        logger.warning("wechat jscode2session failed: %s", data)
        raise WechatApiError("WECHAT_CODE_INVALID", data.get("errmsg") or "微信登录 code 无效")

    openid = data.get("openid")
    if not openid:
        raise WechatApiError("WECHAT_BAD_RESPONSE", "微信未返回 openid")

    return {
        "openid": openid,
        "unionid": data.get("unionid") or "",
    }


def create_bind_ticket(openid: str, unionid: str = "") -> str:
    ticket = secrets.token_urlsafe(32)
    cache.set(
        f"{BIND_TICKET_PREFIX}{ticket}",
        {"openid": openid, "unionid": unionid or ""},
        timeout=BIND_TICKET_TTL_SECONDS,
    )
    return ticket


def consume_bind_ticket(ticket: str) -> dict | None:
    """校验并一次性消费 bind_ticket，返回 {openid, unionid} 或 None。"""
    if not ticket:
        return None
    key = f"{BIND_TICKET_PREFIX}{ticket}"
    payload = cache.get(key)
    if not payload:
        return None
    cache.delete(key)
    if not isinstance(payload, dict) or not payload.get("openid"):
        return None
    return {
        "openid": payload["openid"],
        "unionid": payload.get("unionid") or "",
    }
