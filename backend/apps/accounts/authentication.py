from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication


def isTokenRevoked(user, token) -> bool:
    """Token issued at or before user.auth_revoked_at is no longer accepted.

    iat has second precision, so a token issued within the revoke second is rejected too
    (fail closed); a re-login in that same second simply has to be retried.
    """
    revoked_at = getattr(user, "auth_revoked_at", None)
    if not revoked_at:
        return False
    issued_at = token.get("iat")
    if issued_at is None:
        return True
    return int(issued_at) <= int(revoked_at.timestamp())


class RevocableJWTAuthentication(JWTAuthentication):
    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        if isTokenRevoked(user, validated_token):
            raise AuthenticationFailed("登录已失效，请重新登录", code="token_revoked")
        return user
