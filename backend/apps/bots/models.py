from django.conf import settings
from django.db import models

from apps.common.permissions import ALL_WORK_STAGES


def defaultStageFlags(enabled: bool = False) -> dict:
    return {stage: bool(enabled) for stage in sorted(ALL_WORK_STAGES)}


class BotBinding(models.Model):
    """One bot user bound to one owner. Token plaintext shown only on create/rotate."""

    bot_user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="bot_binding",
    )
    owner_user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="owned_bot_binding",
    )
    api_token_hash = models.CharField(max_length=64, unique=True, db_index=True)
    notify_webhook_url = models.URLField(max_length=500, blank=True, default="")
    mention_notify_enabled = models.BooleanField(default=True)
    daily_summary_enabled = models.BooleanField(default=True)
    stage_file_view = models.JSONField(default=defaultStageFlags)
    stage_upload = models.JSONField(default=defaultStageFlags)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return f"BotBinding#{self.id} bot={self.bot_user_id} owner={self.owner_user_id}"

    def canViewStage(self, stage: str) -> bool:
        return bool((self.stage_file_view or {}).get(stage))

    def canUploadStage(self, stage: str) -> bool:
        return bool((self.stage_upload or {}).get(stage))
