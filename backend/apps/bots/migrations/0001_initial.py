import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

import apps.bots.models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="BotBinding",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("api_token_hash", models.CharField(db_index=True, max_length=64, unique=True)),
                ("notify_webhook_url", models.URLField(blank=True, default="", max_length=500)),
                ("mention_notify_enabled", models.BooleanField(default=True)),
                ("daily_summary_enabled", models.BooleanField(default=True)),
                ("stage_file_view", models.JSONField(default=apps.bots.models.defaultStageFlags)),
                ("stage_upload", models.JSONField(default=apps.bots.models.defaultStageFlags)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "bot_user",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="bot_binding",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "owner_user",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="owned_bot_binding",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={"ordering": ["-id"]},
        ),
    ]
