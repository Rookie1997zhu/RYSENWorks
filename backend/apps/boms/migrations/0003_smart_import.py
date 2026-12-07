from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0028_stageattachment_file_size"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("boms", "0002_new_format_fields"),
    ]

    operations = [
        migrations.AddField(
            model_name="bomitem",
            name="price_missing",
            field=models.BooleanField(
                default=False,
                help_text="True when source has no quote; distinct from zero unit price.",
            ),
        ),
        migrations.CreateModel(
            name="BomSmartImport",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "source_file",
                    models.FileField(upload_to="bom_smart_imports/%Y/%m/"),
                ),
                (
                    "original_name",
                    models.CharField(blank=True, default="", max_length=255),
                ),
                (
                    "file_sha256",
                    models.CharField(
                        blank=True, db_index=True, default="", max_length=64
                    ),
                ),
                (
                    "source_kind",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("standard_xlsx", "标准 Excel"),
                            ("hetero_xlsx", "异构 Excel"),
                            ("text_pdf", "文字 PDF"),
                            ("scan_pdf", "扫描 PDF"),
                            ("mixed_pdf", "混合 PDF"),
                        ],
                        default="",
                        max_length=20,
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("pending", "排队中"),
                            ("processing", "识别中"),
                            ("ready", "待核对"),
                            ("confirmed", "已确认"),
                            ("failed", "失败"),
                            ("cancelled", "已取消"),
                        ],
                        default="pending",
                        max_length=20,
                    ),
                ),
                ("error", models.CharField(blank=True, default="", max_length=500)),
                ("preview", models.JSONField(blank=True, default=dict)),
                ("warnings", models.JSONField(blank=True, default=list)),
                ("gemini_calls", models.PositiveIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("extracted_at", models.DateTimeField(blank=True, null=True)),
                ("confirmed_at", models.DateTimeField(blank=True, null=True)),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="bom_smart_imports",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "order",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="bom_smart_imports",
                        to="orders.order",
                    ),
                ),
                (
                    "result_bom",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="smart_imports",
                        to="boms.bom",
                    ),
                ),
            ],
            options={
                "ordering": ["-id"],
            },
        ),
        migrations.AddIndex(
            model_name="bomsmartimport",
            index=models.Index(
                fields=["order", "file_sha256"], name="bom_smart_order_sha"
            ),
        ),
    ]
