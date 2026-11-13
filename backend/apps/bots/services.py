from __future__ import annotations

import logging
import secrets
from urllib.parse import urlparse

import requests
from django.contrib.auth import get_user_model
from django.db import transaction

from apps.bots.models import BotBinding, defaultStageFlags
from apps.bots.tokens import generateBotToken, hashBotToken

logger = logging.getLogger(__name__)
User = get_user_model()

WEBHOOK_TIMEOUT_SEC = 5


def isBotUser(user) -> bool:
    return bool(user and getattr(user, "is_authenticated", False) and user.role == User.Role.BOT)


def getBotBinding(user) -> BotBinding | None:
    if not isBotUser(user):
        return None
    return (
        BotBinding.objects.select_related("owner_user", "bot_user")
        .filter(bot_user=user, is_active=True)
        .first()
    )


def effectiveOwner(user):
    """For bot requests, business data scope follows owner; otherwise the user itself."""
    binding = getattr(user, "_bot_binding", None)
    if binding is None and isBotUser(user):
        binding = getBotBinding(user)
    if binding and binding.owner_user_id:
        return binding.owner_user
    return user


def validateWebhookUrl(url: str) -> str:
    text = (url or "").strip()
    if not text:
        return ""
    parsed = urlparse(text)
    if parsed.scheme != "https":
        raise ValueError("NOTIFY_WEBHOOK_HTTPS_REQUIRED")
    if not parsed.hostname:
        raise ValueError("NOTIFY_WEBHOOK_INVALID")
    host = parsed.hostname.lower()
    if host in {"localhost", "127.0.0.1", "0.0.0.0", "::1"} or host.endswith(".local"):
        raise ValueError("NOTIFY_WEBHOOK_HOST_BLOCKED")
    return text


def normalizeStageFlags(raw) -> dict:
    base = defaultStageFlags(False)
    if not isinstance(raw, dict):
        return base
    for key in base:
        if key in raw:
            base[key] = bool(raw[key])
    return base


@transaction.atomic
def createOrGetBindingForOwner(*, owner) -> tuple[BotBinding, str | None]:
    """Return (binding, plaintext_token_or_None). Token only when newly created."""
    existing = (
        BotBinding.objects.select_related("bot_user", "owner_user")
        .filter(owner_user=owner)
        .first()
    )
    if existing:
        return existing, None

    username = f"bot_{owner.id}_{secrets.token_hex(4)}"
    while User.objects.filter(username=username).exists():
        username = f"bot_{owner.id}_{secrets.token_hex(4)}"
    bot_user = User.objects.create_user(
        username=username,
        password=secrets.token_urlsafe(24),
        role=User.Role.BOT,
        is_active=True,
        first_name=f"Bot@{owner.username}",
    )
    raw = generateBotToken()
    binding = BotBinding.objects.create(
        bot_user=bot_user,
        owner_user=owner,
        api_token_hash=hashBotToken(raw),
        stage_file_view=defaultStageFlags(False),
        stage_upload=defaultStageFlags(False),
    )
    return binding, raw


@transaction.atomic
def rotateBotToken(binding: BotBinding) -> str:
    raw = generateBotToken()
    binding.api_token_hash = hashBotToken(raw)
    binding.save(update_fields=["api_token_hash", "updated_at"])
    return raw


def postMentionWebhook(*, binding: BotBinding, payload: dict) -> None:
    url = (binding.notify_webhook_url or "").strip()
    if not url or not binding.mention_notify_enabled or not binding.is_active:
        return
    try:
        validateWebhookUrl(url)
    except ValueError:
        logger.warning("bot mention webhook skipped invalid url binding=%s", binding.id)
        return
    try:
        resp = requests.post(url, json=payload, timeout=WEBHOOK_TIMEOUT_SEC, allow_redirects=False)
        if resp.status_code >= 400:
            logger.warning(
                "bot mention webhook bad status binding=%s status=%s",
                binding.id,
                resp.status_code,
            )
    except Exception:
        logger.exception("bot mention webhook failed binding=%s", binding.id)


def enqueueMentionWebhook(binding_id: int, payload: dict) -> None:
    try:
        import django_rq
        from rq import Retry

        queue = django_rq.get_queue("default")
        queue.enqueue(
            deliverMentionWebhookJob,
            binding_id,
            payload,
            job_timeout=30,
            result_ttl=600,
            failure_ttl=86400,
            retry=Retry(max=1, interval=[10]),
        )
    except Exception:
        # Fallback sync if RQ unavailable (tests / degraded)
        deliverMentionWebhookJob(binding_id, payload)


def deliverMentionWebhookJob(binding_id: int, payload: dict) -> None:
    binding = (
        BotBinding.objects.filter(pk=binding_id, is_active=True)
        .select_related("owner_user", "bot_user")
        .first()
    )
    if not binding:
        return
    postMentionWebhook(binding=binding, payload=payload)
