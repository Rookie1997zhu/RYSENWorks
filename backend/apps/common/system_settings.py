"""Console-managed configuration with env/settings fallback.

Stored values win over settings; a field that was never saved in the console keeps following .env.
Reads hit the DB directly (one indexed row) so backend, worker and scheduler never disagree.
"""

import base64
import hashlib
import logging

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings

from apps.common.models import SystemSetting

logger = logging.getLogger(__name__)

REMINDER_KEY = "reminder"
AI_KEY = "ai"

AI_PROVIDERS = ("kimi", "gemini")


def _stored(key: str) -> dict:
    row = SystemSetting.objects.filter(key=key).only("value").first()
    return dict(row.value) if row and isinstance(row.value, dict) else {}


def _save(key: str, value: dict, user) -> None:
    SystemSetting.objects.update_or_create(key=key, defaults={"value": value, "updated_by": user})


def _reminderDefaults() -> dict:
    return {
        "enabled": bool(getattr(settings, "REMINDER_ENABLED", True)),
        "run_at": getattr(settings, "REMINDER_RUN_AT", "09:00"),
        "delivery_offsets": list(getattr(settings, "REMINDER_DELIVERY_OFFSETS", [7, 3, 1, 0])),
        "milestone_offsets": list(getattr(settings, "REMINDER_MILESTONE_OFFSETS", [3, 1, 0])),
        "overdue_days": int(getattr(settings, "REMINDER_OVERDUE_DAYS", 3)),
        "attention_ahead_days": int(getattr(settings, "REMINDER_ATTENTION_AHEAD_DAYS", 7)),
        "attention_overdue_days": int(getattr(settings, "REMINDER_ATTENTION_OVERDUE_DAYS", 30)),
    }


def reminderConfig() -> dict:
    config = _reminderDefaults()
    stored = _stored(REMINDER_KEY)
    config.update({field: stored[field] for field in config if field in stored})
    return config


def updateReminderConfig(values: dict, user) -> dict:
    stored = _stored(REMINDER_KEY)
    stored.update({field: values[field] for field in _reminderDefaults() if field in values})
    _save(REMINDER_KEY, stored, user)
    return reminderConfig()


def _fernet() -> Fernet:
    # Derived from SECRET_KEY: rotating SECRET_KEY makes stored AI keys undecryptable (re-enter them).
    digest = hashlib.sha256(f"erp-system-setting:{settings.SECRET_KEY}".encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encryptSecret(plain: str) -> str:
    return _fernet().encrypt(plain.encode("utf-8")).decode("ascii")


def decryptSecret(token: str) -> str | None:
    try:
        return _fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        logger.warning("system setting secret cannot be decrypted (SECRET_KEY rotated?)")
        return None


def maskSecret(secret: str) -> str:
    if not secret:
        return ""
    if len(secret) <= 8:
        return "****"
    return f"{secret[:4]}****{secret[-4:]}"


def _aiDefaults() -> dict:
    return {
        "provider": "kimi",
        "model": getattr(settings, "KIMI_MODEL", "kimi-k3"),
        "weekly_report_enabled": False,
        "weekly_report_weekday": 0,
    }


def aiConfig() -> dict:
    """Server-side only: contains the plaintext key. Never serialize this dict to a response."""
    config = _aiDefaults()
    stored = _stored(AI_KEY)
    config.update({field: stored[field] for field in config if field in stored})
    provider = (config.get("provider") or "kimi").strip().lower()
    if provider not in AI_PROVIDERS:
        provider = "kimi"
    config["provider"] = provider
    if not (config.get("model") or "").strip():
        config["model"] = (
            getattr(settings, "KIMI_MODEL", "kimi-k3")
            if provider == "kimi"
            else getattr(settings, "GEMINI_MODEL", "gemini-3.6-flash")
        )
    api_key = ""
    key_source = "none"
    key_invalid = False
    if stored.get("api_key_encrypted"):
        decrypted = decryptSecret(stored["api_key_encrypted"])
        if decrypted:
            api_key, key_source = decrypted, "console"
        else:
            key_invalid = True
    if not api_key:
        if provider == "kimi" and getattr(settings, "KIMI_API_KEY", ""):
            api_key, key_source = settings.KIMI_API_KEY, "env"
        elif provider == "gemini" and getattr(settings, "GEMINI_API_KEY", ""):
            api_key, key_source = settings.GEMINI_API_KEY, "env"
    config.update(api_key=api_key, key_source=key_source, key_invalid=key_invalid)
    return config


def aiConfigPublic() -> dict:
    config = aiConfig()
    api_key = config.pop("api_key")
    config["api_key_masked"] = maskSecret(api_key)
    config["api_key_configured"] = bool(api_key)
    return config


def updateAiConfig(values: dict, user) -> dict:
    """Empty api_key keeps the stored key; clear_api_key removes it (falls back to env)."""
    stored = _stored(AI_KEY)
    stored.update({field: values[field] for field in _aiDefaults() if field in values})
    if values.get("clear_api_key"):
        stored.pop("api_key_encrypted", None)
    elif values.get("api_key"):
        stored["api_key_encrypted"] = encryptSecret(values["api_key"].strip())
    _save(AI_KEY, stored, user)
    logger.info(
        "ai config updated user_id=%s key_changed=%s key_cleared=%s",
        getattr(user, "id", None),
        bool(values.get("api_key")),
        bool(values.get("clear_api_key")),
    )
    return aiConfigPublic()
