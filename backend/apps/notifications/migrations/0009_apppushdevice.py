from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("notifications", "0008_orderdatereminderlog_and_more"),
    ]

    operations = [
        migrations.CreateModel(
            name="AppPushDevice",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("client_id", models.CharField(max_length=128, unique=True)),
                (
                    "platform",
                    models.CharField(
                        choices=[("android", "Android")],
                        default="android",
                        max_length=20,
                    ),
                ),
                ("app_version", models.CharField(blank=True, default="", max_length=32)),
                ("is_active", models.BooleanField(default=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="app_push_devices",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
        ),
        migrations.AddIndex(
            model_name="apppushdevice",
            index=models.Index(fields=["user", "is_active"], name="apppush_user_active"),
        ),
    ]
