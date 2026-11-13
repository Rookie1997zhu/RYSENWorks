from rest_framework import authentication, exceptions

from apps.bots.models import BotBinding
from apps.bots.tokens import hashBotToken, looksLikeBotToken


class BotTokenAuthentication(authentication.BaseAuthentication):
    """Authenticate `Authorization: Bearer erpbot_...` against BotBinding.api_token_hash."""

    keyword = "Bearer"

    def authenticate(self, request):
        header = authentication.get_authorization_header(request).decode("utf-8")
        if not header:
            return None
        parts = header.split()
        if len(parts) != 2 or parts[0] != self.keyword:
            return None
        raw = parts[1].strip()
        if not looksLikeBotToken(raw):
            return None

        token_hash = hashBotToken(raw)
        binding = (
            BotBinding.objects.select_related("bot_user", "owner_user")
            .filter(api_token_hash=token_hash, is_active=True)
            .first()
        )
        if not binding:
            raise exceptions.AuthenticationFailed(
                "Bot Token 无效或已停用", code="BOT_TOKEN_INVALID"
            )
        bot_user = binding.bot_user
        if not bot_user.is_active:
            raise exceptions.AuthenticationFailed(
                "Bot 账号已停用", code="BOT_USER_INACTIVE"
            )
        # Attach binding for downstream permission / scope helpers.
        bot_user._bot_binding = binding
        request.bot_binding = binding
        return (bot_user, raw)
