"""Bot API token helpers. Plaintext format: erpbot_<urlsafe>."""
from __future__ import annotations

import hashlib
import secrets

BOT_TOKEN_PREFIX = "erpbot_"


def generateBotToken() -> str:
    return f"{BOT_TOKEN_PREFIX}{secrets.token_urlsafe(32)}"


def hashBotToken(raw: str) -> str:
    return hashlib.sha256((raw or "").encode("utf-8")).hexdigest()


def looksLikeBotToken(raw: str) -> bool:
    return isinstance(raw, str) and raw.startswith(BOT_TOKEN_PREFIX) and len(raw) > len(BOT_TOKEN_PREFIX) + 8
