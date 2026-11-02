import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("archive", "0002_rename_archive_indexes"),
    ]

    operations = [
        migrations.AlterField(
            model_name="historicalorder",
            name="parse_status",
            field=models.CharField(
                choices=[
                    ("metadata_only", "Metadata only"),
                    ("pending_extract", "Pending extract"),
                    ("extracted", "Extracted"),
                    ("extract_partial", "Extract partial"),
                    ("extract_failed", "Extract failed"),
                ],
                default="metadata_only",
                max_length=32,
            ),
        ),
        migrations.CreateModel(
            name="HistoricalQuote",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("product_name", models.CharField(blank=True, default="", max_length=300)),
                ("spec_summary", models.CharField(blank=True, default="", max_length=500)),
                ("qty", models.DecimalField(blank=True, decimal_places=4, max_digits=18, null=True)),
                (
                    "currency",
                    models.CharField(
                        choices=[("CNY", "CNY"), ("KRW", "KRW"), ("UNKNOWN", "Unknown")],
                        db_index=True,
                        default="UNKNOWN",
                        max_length=16,
                    ),
                ),
                ("unit_price", models.DecimalField(blank=True, decimal_places=4, max_digits=18, null=True)),
                ("quote_date", models.DateField(blank=True, null=True)),
                (
                    "extract_confidence",
                    models.CharField(
                        choices=[("high", "High"), ("medium", "Medium"), ("low", "Low")],
                        db_index=True,
                        default="low",
                        max_length=16,
                    ),
                ),
                ("extract_method", models.CharField(default="rules_v1", max_length=32)),
                ("raw_payload", models.JSONField(blank=True, default=dict)),
                (
                    "review_status",
                    models.CharField(
                        choices=[
                            ("pending", "Pending"),
                            ("approved", "Approved"),
                            ("rejected", "Rejected"),
                        ],
                        db_index=True,
                        default="pending",
                        max_length=16,
                    ),
                ),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("review_notes", models.TextField(blank=True, default="")),
                ("parse_error", models.CharField(blank=True, default="", max_length=200)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "historical_order",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="quotes",
                        to="archive.historicalorder",
                    ),
                ),
                (
                    "reviewed_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="reviewed_historical_quotes",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "source_file",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="quotes",
                        to="archive.archivefile",
                    ),
                ),
            ],
            options={
                "ordering": ["-id"],
            },
        ),
        migrations.AddIndex(
            model_name="historicalquote",
            index=models.Index(fields=["historical_order", "review_status"], name="archive_his_histori_8f2a1c_idx"),
        ),
        migrations.AddIndex(
            model_name="historicalquote",
            index=models.Index(fields=["source_file", "review_status"], name="archive_his_source__4c9e2b_idx"),
        ),
        migrations.AddIndex(
            model_name="historicalquote",
            index=models.Index(fields=["extract_confidence", "review_status"], name="archive_his_extract_1a7d3e_idx"),
        ),
    ]
