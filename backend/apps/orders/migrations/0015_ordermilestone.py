import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("orders", "0014_stagecomment_parent"),
    ]

    operations = [
        migrations.CreateModel(
            name="OrderMilestone",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("confirm_sample", "确认样"),
                            ("pre_production_sample", "产前样"),
                            ("bulk_sample", "大货样"),
                            ("checkpoint", "节点"),
                            ("other", "其他"),
                        ],
                        default="confirm_sample",
                        max_length=32,
                    ),
                ),
                ("date", models.DateField()),
                ("title", models.CharField(blank=True, default="", max_length=200)),
                ("quantity", models.PositiveIntegerField(blank=True, null=True)),
                ("is_done", models.BooleanField(default=False)),
                ("done_at", models.DateField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "created_by",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="created_milestones",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "order",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="milestones",
                        to="orders.order",
                    ),
                ),
            ],
            options={
                "ordering": ["date", "id"],
            },
        ),
        migrations.AddIndex(
            model_name="ordermilestone",
            index=models.Index(fields=["order", "date"], name="order_milestone_order_date"),
        ),
        migrations.AddIndex(
            model_name="ordermilestone",
            index=models.Index(fields=["date"], name="order_milestone_date"),
        ),
    ]
