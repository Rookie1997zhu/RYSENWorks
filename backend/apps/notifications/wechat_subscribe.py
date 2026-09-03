"""微信小程序订阅消息发送。"""

from __future__ import annotations

import json
import logging
import re
import urllib.error
import urllib.request
from datetime import datetime

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from apps.common.html_sanitize import strip_html_to_text

logger = logging.getLogger(__name__)

STABLE_TOKEN_URL = "https://api.weixin.qq.com/cgi-bin/stable_token"
SUBSCRIBE_SEND_URL = "https://api.weixin.qq.com/cgi-bin/message/subscribe/send"
STABLE_TOKEN_CACHE_KEY = "wechat:stable_token"

TEMPLATE_SETTING_KEYS = {
    "comment": "WECHAT_SUBSCRIBE_TMPL_COMMENT",
    "upload": "WECHAT_SUBSCRIBE_TMPL_UPLOAD",
    "advance": "WECHAT_SUBSCRIBE_TMPL_ADVANCE",
}


def get_configured_subscribe_templates() -> dict[str, str]:
    """Return {template_key: template_id} for configured templates only."""
    result = {}
    for key, setting_name in TEMPLATE_SETTING_KEYS.items():
        template_id = (getattr(settings, setting_name, "") or "").strip()
        if template_id:
            result[key] = template_id
    return result


def truncate(value: str, max_len: int) -> str:
    text = (value or "").strip()
    if len(text) <= max_len:
        return text
    if max_len <= 1:
        return text[:max_len]
    return text[: max_len - 1] + "…"


def format_subscribe_time(dt: datetime | None) -> str:
    if not dt:
        dt = timezone.now()
    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())
    local_dt = timezone.localtime(dt)
    return local_dt.strftime("%Y年%m月%d日 %H:%M")


def _http_post_json(url: str, payload: dict, timeout: int) -> dict:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.URLError as exc:
        logger.exception("wechat subscribe http error url=%s", url)
        raise RuntimeError("微信接口网络异常") from exc
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        logger.error("wechat subscribe invalid json: %s", raw[:200])
        raise RuntimeError("微信接口返回异常") from exc


def clear_stable_access_token_cache() -> None:
    cache.delete(STABLE_TOKEN_CACHE_KEY)


def get_stable_access_token(*, force_refresh: bool = False) -> str:
    if not force_refresh:
        cached = cache.get(STABLE_TOKEN_CACHE_KEY)
        if cached:
            return cached

    appid = getattr(settings, "WECHAT_MINI_APPID", "") or ""
    secret = getattr(settings, "WECHAT_MINI_SECRET", "") or ""
    if not appid or not secret:
        raise RuntimeError("微信小程序未配置 AppID/Secret")

    timeout = int(getattr(settings, "WECHAT_SUBSCRIBE_TIMEOUT", 10))
    data = _http_post_json(
        STABLE_TOKEN_URL,
        {
            "grant_type": "client_credential",
            "appid": appid,
            "secret": secret,
            "force_refresh": force_refresh,
        },
        timeout,
    )
    errcode = data.get("errcode", 0)
    if errcode:
        logger.warning("wechat stable_token failed: %s", data)
        raise RuntimeError(data.get("errmsg") or "获取 access_token 失败")

    token = data.get("access_token")
    if not token:
        raise RuntimeError("微信未返回 access_token")

    expires_in = int(data.get("expires_in") or 7200)
    cache.set(STABLE_TOKEN_CACHE_KEY, token, timeout=max(expires_in - 300, 60))
    return token


def send_subscribe_message(*, openid: str, template_id: str, page: str, data: dict) -> tuple[bool, int, str]:
    timeout = int(getattr(settings, "WECHAT_SUBSCRIBE_TIMEOUT", 10))

    def _send(token: str) -> dict:
        url = f"{SUBSCRIBE_SEND_URL}?access_token={token}"
        return _http_post_json(
            url,
            {
                "touser": openid,
                "template_id": template_id,
                "page": page,
                "data": data,
                "miniprogram_state": "formal",
                "lang": "zh_CN",
            },
            timeout,
        )

    token = get_stable_access_token()
    payload = _send(token)
    errcode = int(payload.get("errcode") or 0)
    errmsg = payload.get("errmsg") or ""

    if errcode in (40001, 42001):
        clear_stable_access_token_cache()
        token = get_stable_access_token(force_refresh=True)
        payload = _send(token)
        errcode = int(payload.get("errcode") or 0)
        errmsg = payload.get("errmsg") or ""

    if errcode:
        logger.warning(
            "wechat subscribe send failed openid=***%s template=%s errcode=%s errmsg=%s",
            (openid or "")[-4:],
            template_id,
            errcode,
            errmsg,
        )
        return False, errcode, errmsg

    return True, 0, ""


def build_subscribe_page(order_id: int) -> str:
    page_base = (getattr(settings, "WECHAT_SUBSCRIBE_PAGE", "") or "pages/order-detail/index").strip()
    page_base = page_base.lstrip("/")
    return f"{page_base}?id={order_id}"


def build_subscribe_payload(notification) -> tuple[str, dict] | None:
    """Return (template_key, wechat_data) or None if unsupported/unconfigured."""
    from apps.orders.models import Order
    from apps.orders.serializers import user_display_name

    templates = get_configured_subscribe_templates()
    event_type = notification.event_type
    template_lookup = "comment" if event_type in ("mention", "reply") else event_type
    if template_lookup not in templates:
        return None

    order = notification.order
    stage_labels = dict(Order.Stage.choices)
    actor_name = user_display_name(notification.actor)
    created_at = notification.created_at

    if event_type == "comment":
        summary = strip_html_to_text(notification.summary or "")
        if not summary and notification.comment_id:
            summary = strip_html_to_text(notification.comment.content or "")
        return event_type, {
            "character_string1": {"value": truncate(order.order_no or "-", 32)},
            "thing2": {"value": truncate(order.name or order.order_no or "-", 20)},
            "name3": {"value": truncate(actor_name or "-", 20)},
            "thing4": {"value": truncate(summary or "-", 20)},
        }

    if event_type == "upload":
        file_name = notification.summary or ""
        if notification.attachment_id:
            file_name = notification.attachment.original_name or file_name
        return event_type, {
            "character_string1": {"value": truncate(order.order_no or "-", 32)},
            "thing2": {"value": truncate(file_name or "-", 20)},
            "name3": {"value": truncate(actor_name or "-", 20)},
            "time4": {"value": format_subscribe_time(created_at)},
        }

    if event_type == "advance":
        stage_label = stage_labels.get(notification.stage, notification.stage)
        return event_type, {
            "character_string1": {"value": truncate(order.order_no or "-", 32)},
            "thing2": {"value": truncate(order.name or order.order_no or "-", 20)},
            "phrase3": {"value": truncate(stage_label or "-", 5)},
            "time4": {"value": format_subscribe_time(created_at)},
        }

    if event_type == "mention":
        summary = strip_html_to_text(notification.summary or "")
        return "comment", {
            "character_string1": {"value": truncate(order.order_no or "-", 32)},
            "thing2": {"value": truncate(order.name or order.order_no or "-", 20)},
            "name3": {"value": truncate(actor_name or "-", 20)},
            "thing4": {"value": truncate(summary or "有人提到了你", 20)},
        }

    if event_type == "reply":
        summary = strip_html_to_text(notification.summary or "")
        return "comment", {
            "character_string1": {"value": truncate(order.order_no or "-", 32)},
            "thing2": {"value": truncate(order.name or order.order_no or "-", 20)},
            "name3": {"value": truncate(actor_name or "-", 20)},
            "thing4": {"value": truncate(summary or "有人回复了你", 20)},
        }

    return None
