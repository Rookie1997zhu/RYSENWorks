"""Provider-aware AI text/JSON generation (Gemini + Kimi/Moonshot)."""
from __future__ import annotations

import base64
import json
import logging
import re
from typing import Any

import httpx
from django.conf import settings

logger = logging.getLogger(__name__)


class AiNotConfiguredError(Exception):
    pass


class AiRequestError(Exception):
    pass


def _provider(config: dict) -> str:
    return (config.get("provider") or "gemini").strip().lower()


def resolveAiConfig(ai_config: dict | None = None) -> dict:
    from apps.common.system_settings import aiConfig

    config = dict(ai_config or aiConfig())
    provider = _provider(config)
    api_key = (config.get("api_key") or "").strip()
    model = (config.get("model") or "").strip()

    if provider == "kimi":
        if not api_key and getattr(settings, "KIMI_API_KEY", ""):
            api_key = settings.KIMI_API_KEY
            config["key_source"] = config.get("key_source") or "env"
        if not model:
            model = getattr(settings, "KIMI_MODEL", "kimi-k3")
        config["base_url"] = getattr(
            settings, "KIMI_BASE_URL", "https://api.moonshot.cn/v1"
        ).rstrip("/")
    else:
        if not api_key and getattr(settings, "GEMINI_API_KEY", ""):
            api_key = settings.GEMINI_API_KEY
            config["key_source"] = config.get("key_source") or "env"
        if not model:
            model = getattr(settings, "GEMINI_MODEL", "gemini-3.6-flash")

    config["provider"] = provider
    config["api_key"] = api_key
    config["model"] = model
    if not api_key:
        raise AiNotConfiguredError(f"{provider} API key not configured")
    return config


def _stripFence(text: str) -> str:
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json|html)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _kimiMessages(prompt: str, image_parts: list[dict] | None = None) -> list[dict]:
    if not image_parts:
        return [{"role": "user", "content": prompt}]
    content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
    for part in image_parts:
        mime = part.get("mime_type") or "image/jpeg"
        data = part.get("data")
        if isinstance(data, str):
            b64 = data
        else:
            b64 = base64.b64encode(data or b"").decode("ascii")
        content.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:{mime};base64,{b64}"},
            }
        )
    return [{"role": "user", "content": content}]


def _callKimi(
    config: dict,
    *,
    prompt: str,
    image_parts: list[dict] | None = None,
    json_mode: bool = False,
) -> str:
    timeout = getattr(settings, "GEMINI_TRANSLATE_TIMEOUT", 30)
    model = config["model"]
    # Legacy moonshot-v1 text models need a dedicated vision variant; kimi-k3 is natively multimodal.
    if image_parts and model.startswith("moonshot-v1") and "vision" not in model.lower():
        model = getattr(settings, "KIMI_VISION_MODEL", "kimi-k3")
    # kimi-k3 only accepts temperature=1; older moonshot-v1 models allow lower values.
    temperature = 1 if model.startswith("kimi-k3") else 0.2
    payload: dict[str, Any] = {
        "model": model,
        "messages": _kimiMessages(prompt, image_parts),
        "temperature": temperature,
    }
    # kimi-k3 always thinks; keep effort low for structured extraction latency.
    if model.startswith("kimi-k3"):
        payload["reasoning_effort"] = "low"
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    headers = {
        "Authorization": f"Bearer {config['api_key']}",
        "Content-Type": "application/json",
    }
    url = f"{config['base_url']}/chat/completions"
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, headers=headers, json=payload)
    except Exception as exc:
        raise AiRequestError(f"Kimi request failed: {exc}") from exc
    if resp.status_code >= 400:
        raise AiRequestError(
            f"Kimi HTTP {resp.status_code}: {(resp.text or '')[:240]}"
        )
    try:
        data = resp.json()
        text = data["choices"][0]["message"]["content"]
    except Exception as exc:
        raise AiRequestError("Kimi response parse failed") from exc
    return _stripFence(text or "")


def _callGemini(
    config: dict,
    *,
    prompt: str,
    image_parts: list[dict] | None = None,
    json_mode: bool = False,
) -> str:
    import google.generativeai as genai

    genai.configure(api_key=config["api_key"])
    model = genai.GenerativeModel(config["model"])
    content: list[Any] = [prompt]
    if image_parts:
        for part in image_parts:
            data = part.get("data")
            if isinstance(data, str):
                data = base64.b64decode(data)
            content.append(
                {"mime_type": part.get("mime_type") or "image/jpeg", "data": data}
            )
    generation_config = {}
    if json_mode:
        generation_config["response_mime_type"] = "application/json"
    timeout = getattr(settings, "GEMINI_TRANSLATE_TIMEOUT", 30)
    response = model.generate_content(
        content,
        generation_config=generation_config or None,
        request_options={"timeout": timeout},
    )
    return _stripFence(getattr(response, "text", "") or "")


def generateText(
    prompt: str,
    *,
    ai_config: dict | None = None,
    image_parts: list[dict] | None = None,
) -> str:
    config = resolveAiConfig(ai_config)
    if _provider(config) == "kimi":
        return _callKimi(config, prompt=prompt, image_parts=image_parts, json_mode=False)
    return _callGemini(config, prompt=prompt, image_parts=image_parts, json_mode=False)


def generateJson(
    prompt: str,
    *,
    ai_config: dict | None = None,
    image_parts: list[dict] | None = None,
) -> dict:
    config = resolveAiConfig(ai_config)
    if _provider(config) == "kimi":
        text = _callKimi(config, prompt=prompt, image_parts=image_parts, json_mode=True)
    else:
        text = _callGemini(config, prompt=prompt, image_parts=image_parts, json_mode=True)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise AiRequestError("AI returned non-JSON") from exc
    if not isinstance(data, dict):
        raise AiRequestError("AI returned non-object JSON")
    return data
