import json
from typing import Any

from django.core.signing import BadSignature, SignatureExpired, TimestampSigner

SIGNER = TimestampSigner(salt="erp-stage-media-v1")
DEFAULT_MAX_AGE = 3600


def signPayload(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return SIGNER.sign(raw)


def unsignPayload(token: str, max_age: int = DEFAULT_MAX_AGE) -> dict[str, Any]:
    try:
        raw = SIGNER.unsign(token, max_age=max_age)
    except SignatureExpired as exc:
        raise ValueError("SIGNED_URL_EXPIRED") from exc
    except BadSignature as exc:
        raise ValueError("SIGNED_URL_INVALID") from exc
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise ValueError("SIGNED_URL_INVALID")
    return payload
