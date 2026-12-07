import hashlib
import json
import logging
import re
import time

from django.conf import settings
from django.core.cache import cache

from apps.common.html_sanitize import sanitize_html

logger = logging.getLogger(__name__)

LANG_MAP = {
    "zh-CN": "Simplified Chinese",
    "ko-KR": "Korean",
}


class GeminiNotConfiguredError(Exception):
    pass


class GeminiTranslateError(Exception):
    pass


class GeminiRateLimitError(Exception):
    pass


def _plain_text_length(html: str) -> int:
    text = re.sub(r"<[^>]+>", " ", html or "")
    return len(re.sub(r"\s+", " ", text).strip())


def _cache_key(html: str, target_lang: str) -> str:
    digest = hashlib.sha256(f"{target_lang}:{html}".encode("utf-8")).hexdigest()
    return f"gemini:translate:{digest}"


_CIRCUIT_OPEN_KEY = "gemini:circuit:open"
_CIRCUIT_FAILURE_KEY = "gemini:circuit:failures"


def _incr_counter(key: str, timeout: int) -> int:
    """原子自增计数器；key 不存在时先以 add 建立，避免读改写竞态。"""
    cache.add(key, 0, timeout=timeout)
    try:
        return cache.incr(key)
    except ValueError:
        # key 在 add 与 incr 之间过期，按首次计数处理
        cache.set(key, 1, timeout=timeout)
        return 1


def _check_rate_limit(user_id: int) -> None:
    limit = getattr(settings, "GEMINI_TRANSLATE_RATE_LIMIT", 10)
    window = getattr(settings, "GEMINI_TRANSLATE_RATE_WINDOW", 60)
    key = f"gemini:rate:{user_id}"
    if _incr_counter(key, window) > limit:
        raise GeminiRateLimitError("rate limit exceeded")


def _check_circuit() -> None:
    """熔断期内直接失败，避免连续外部故障时逐个请求占满线程。"""
    if cache.get(_CIRCUIT_OPEN_KEY):
        raise GeminiTranslateError("translate service temporarily unavailable")


def _record_success() -> None:
    cache.delete(_CIRCUIT_FAILURE_KEY)


def _record_failure() -> None:
    threshold = getattr(settings, "GEMINI_CIRCUIT_FAILURE_THRESHOLD", 3)
    cooldown = getattr(settings, "GEMINI_CIRCUIT_COOLDOWN", 60)
    failures = _incr_counter(_CIRCUIT_FAILURE_KEY, cooldown)
    if failures >= threshold:
        cache.set(_CIRCUIT_OPEN_KEY, "1", timeout=cooldown)
        cache.delete(_CIRCUIT_FAILURE_KEY)
        logger.warning(
            "Gemini translate circuit opened after %s consecutive failures, cooldown=%ss",
            failures,
            cooldown,
        )


def configuredGeminiModel(ai_config: dict | None = None):
    """Gemini SDK model only. Prefer generateText/generateJson for provider-aware calls."""
    from apps.common.ai_client import resolveAiConfig

    try:
        config = resolveAiConfig(ai_config)
    except Exception as exc:
        raise GeminiNotConfiguredError("AI API key not configured") from exc
    if (config.get("provider") or "").lower() != "gemini":
        raise GeminiNotConfiguredError(
            "Current AI provider is not Gemini; use apps.common.ai_client instead"
        )
    import google.generativeai as genai

    genai.configure(api_key=config["api_key"])
    return genai.GenerativeModel(config["model"])


def translate_html(html: str, target_lang: str, *, user_id: int | None = None) -> str:
    from apps.common.system_settings import aiConfig

    from apps.common.ai_client import AiNotConfiguredError, AiRequestError, generateText

    ai_config = aiConfig()
    if not ai_config["api_key"]:
        raise GeminiNotConfiguredError("AI API key not configured")

    if target_lang not in LANG_MAP:
        raise ValueError(f"Unsupported target_lang: {target_lang}")

    max_chars = getattr(settings, "GEMINI_TRANSLATE_MAX_CHARS", 8000)
    if _plain_text_length(html) > max_chars:
        raise GeminiTranslateError(f"input exceeds {max_chars} characters")

    if user_id is not None:
        _check_rate_limit(user_id)

    cache_key = _cache_key(html, target_lang)
    cached = cache.get(cache_key)
    if cached:
        logger.info("AI translate cache hit target_lang=%s user_id=%s", target_lang, user_id)
        return cached

    _check_circuit()

    target_name = LANG_MAP[target_lang]
    prompt = (
        f"You are a professional translator. Translate the visible text in the following HTML "
        f"to {target_name}.\n\n"
        "Rules:\n"
        "- Preserve all HTML tags, attributes, structure, image src URLs, and link href URLs exactly.\n"
        "- Only translate human-readable text content.\n"
        "- Do NOT wrap the output in markdown code blocks.\n"
        "- Return only the translated HTML, no explanations.\n\n"
        f"HTML:\n{html}"
    )

    started = time.perf_counter()
    try:
        text = generateText(prompt, ai_config=ai_config)
        translated = sanitize_html(text)
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        logger.info(
            "AI translate ok provider=%s elapsed_ms=%s target_lang=%s user_id=%s chars=%s",
            ai_config.get("provider"),
            elapsed_ms,
            target_lang,
            user_id,
            _plain_text_length(html),
        )
        cache_ttl = getattr(settings, "GEMINI_TRANSLATE_CACHE_TTL", 3600)
        cache.set(cache_key, translated, timeout=cache_ttl)
        _record_success()
        return translated
    except GeminiRateLimitError:
        raise
    except AiNotConfiguredError as exc:
        raise GeminiNotConfiguredError(str(exc)) from exc
    except (AiRequestError, Exception) as exc:
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        logger.exception(
            "AI translate failed elapsed_ms=%s target_lang=%s user_id=%s: %s",
            elapsed_ms,
            target_lang,
            user_id,
            exc,
        )
        _record_failure()
        raise GeminiTranslateError(str(exc)) from exc


def _fields_cache_key(fields: dict, target_lang: str) -> str:
    payload = json.dumps(fields, ensure_ascii=False, sort_keys=True)
    digest = hashlib.sha256(f"{target_lang}:{payload}".encode("utf-8")).hexdigest()
    return f"gemini:translate-fields:{digest}"


def _parse_translated_fields(raw: str, fields: dict) -> dict:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        raise GeminiTranslateError("translation response is not valid JSON") from exc
    if not isinstance(parsed, dict):
        raise GeminiTranslateError("translation response is not an object")
    result = {}
    for key in fields:
        value = parsed.get(key)
        if not isinstance(value, str) or not value.strip():
            raise GeminiTranslateError(f"missing translation for {key}")
        result[key] = value.strip()
    return result


def translate_fields(fields: dict, target_lang: str, *, user_id: int | None = None) -> dict:
    """把扁平字符串字段译成目标语言，返回与输入相同的 key。"""
    from apps.common.system_settings import aiConfig

    cleaned = {key: str(value).strip() for key, value in (fields or {}).items() if str(value or "").strip()}
    if not cleaned:
        return {}

    from apps.common.ai_client import AiNotConfiguredError, AiRequestError, generateText

    ai_config = aiConfig()
    if not ai_config["api_key"]:
        raise GeminiNotConfiguredError("AI API key not configured")
    if target_lang not in LANG_MAP:
        raise ValueError(f"Unsupported target_lang: {target_lang}")

    max_chars = getattr(settings, "GEMINI_TRANSLATE_MAX_CHARS", 8000)
    if sum(len(value) for value in cleaned.values()) > max_chars:
        raise GeminiTranslateError(f"input exceeds {max_chars} characters")

    if user_id is not None:
        _check_rate_limit(user_id)

    cache_key = _fields_cache_key(cleaned, target_lang)
    cached = cache.get(cache_key)
    if isinstance(cached, dict):
        logger.info("AI field translate cache hit target_lang=%s user_id=%s", target_lang, user_id)
        return cached

    _check_circuit()
    target_name = LANG_MAP[target_lang]
    payload = json.dumps(cleaned, ensure_ascii=False)
    prompt = (
        f"You are a professional translator. Translate every string value in the following JSON "
        f"object to {target_name}.\n\n"
        "Rules:\n"
        "- Keep every key exactly the same.\n"
        "- Translate only the string values. Do not add, remove, or rename keys.\n"
        "- Do NOT wrap the output in markdown code blocks.\n"
        "- Return only the JSON object, no explanations.\n\n"
        f"JSON:\n{payload}"
    )

    started = time.perf_counter()
    try:
        raw = generateText(prompt, ai_config=ai_config)
        translated = _parse_translated_fields(raw, cleaned)
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        logger.info(
            "AI field translate ok provider=%s elapsed_ms=%s target_lang=%s user_id=%s fields=%s",
            ai_config.get("provider"),
            elapsed_ms,
            target_lang,
            user_id,
            len(cleaned),
        )
        cache_ttl = getattr(settings, "GEMINI_TRANSLATE_CACHE_TTL", 3600)
        cache.set(cache_key, translated, timeout=cache_ttl)
        _record_success()
        return translated
    except GeminiRateLimitError:
        raise
    except AiNotConfiguredError as exc:
        raise GeminiNotConfiguredError(str(exc)) from exc
    except GeminiTranslateError:
        _record_failure()
        raise
    except (AiRequestError, Exception) as exc:
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        logger.exception(
            "AI field translate failed elapsed_ms=%s target_lang=%s user_id=%s: %s",
            elapsed_ms,
            target_lang,
            user_id,
            exc,
        )
        _record_failure()
        raise GeminiTranslateError(str(exc)) from exc
