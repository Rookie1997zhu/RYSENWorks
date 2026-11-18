import ipaddress
import logging

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from apps.accounts.models import LoginLog

logger = logging.getLogger(__name__)
User = get_user_model()

KNOWN_CLIENTS = {"web", "miniapp", "android"}


def clientIp(request) -> str | None:
    """Caddy is the only ingress, so the first X-Forwarded-For hop is the real client."""
    forwarded = (request.META.get("HTTP_X_FORWARDED_FOR") or "").split(",")[0].strip()
    candidate = forwarded or request.META.get("REMOTE_ADDR") or ""
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def requestClient(request, default: str = "web") -> str:
    client = (request.META.get("HTTP_X_CLIENT") or "").strip().lower()
    return client if client in KNOWN_CLIENTS else default


def recordLogin(request, *, method, success, user=None, username="", reason="", client=None) -> None:
    """Login logging must never break the login itself."""
    try:
        if user is None and username:
            user = User.objects.filter(username=username).first()
        LoginLog.objects.create(
            user=user,
            username=(username or getattr(user, "username", ""))[:150],
            method=method,
            success=success,
            reason=reason[:64],
            ip=clientIp(request),
            user_agent=(request.META.get("HTTP_USER_AGENT") or "")[:255],
            client=client or requestClient(request),
        )
    except Exception:
        logger.exception("login log record failed method=%s username=%s", method, username)


def revokeUserTokens(user) -> int:
    """Invalidate every session of the user: access tokens via iat check, refresh tokens via blacklist."""
    now = timezone.now()
    User.objects.filter(pk=user.pk).update(auth_revoked_at=now)
    user.auth_revoked_at = now
    outstanding = OutstandingToken.objects.filter(user=user, expires_at__gt=now, blacklistedtoken__isnull=True)
    blacklisted = BlacklistedToken.objects.bulk_create(
        [BlacklistedToken(token=token) for token in outstanding], ignore_conflicts=True
    )
    logger.info("user tokens revoked user_id=%s blacklisted=%s", user.pk, len(blacklisted))
    return len(blacklisted)
