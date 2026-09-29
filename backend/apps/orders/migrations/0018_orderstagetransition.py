import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("orders", "0017_attachment_display_zone_proforma"),
    ]

    operations = [
        migrations.CreateModel(
            name="OrderStageTransition",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("from_stage", models.CharField(blank=True, default="", max_length=20)),
                ("to_stage", models.CharField(max_length=20)),
                (
                    "kind",
                    models.CharField(
                        choices=[("create", "新建"), ("advance", "推进"), ("rollback", "回档")],
                        max_length=16,
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "actor",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="stage_transitions",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "order",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="stage_transitions",
                        to="orders.order",
                    ),
                ),
            ],
            options={
                "ordering": ["created_at", "id"],
                "indexes": [
                    models.Index(fields=["order", "created_at"], name="stage_order_created"),
                    models.Index(fields=["to_stage", "created_at"], name="stage_to_created"),
                ],
            },
        ),
    ]
