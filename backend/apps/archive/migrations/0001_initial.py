import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("catalog", "0006_bilingual_address_and_end_customer"),
    ]

    operations = [
        migrations.CreateModel(
            name="HistoricalOrder",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("customer_folder", models.CharField(db_index=True, max_length=200)),
                ("customer_name", models.CharField(blank=True, default="", max_length=200)),
                ("year", models.PositiveIntegerField(blank=True, db_index=True, null=True)),
                ("order_folder", models.CharField(max_length=500)),
                ("order_code", models.CharField(db_index=True, max_length=120)),
                ("sibling_group", models.CharField(blank=True, default="", max_length=120)),
                ("flags", models.CharField(blank=True, default="", max_length=200)),
                ("category", models.CharField(blank=True, db_index=True, default="", max_length=64)),
                (
                    "confidence",
                    models.CharField(
                        blank=True,
                        choices=[("high", "High"), ("low", "Low")],
                        db_index=True,
                        default="",
                        max_length=16,
                    ),
                ),
                ("cross_customer_ref_ok", models.BooleanField(default=True)),
                ("zip_policy", models.CharField(blank=True, default="", max_length=64)),
                ("oss_ready", models.BooleanField(default=False)),
                ("primary_quote_path", models.TextField(blank=True, default="")),
                ("cost_paths", models.TextField(blank=True, default="")),
                ("reviewer", models.CharField(blank=True, default="", max_length=100)),
                ("reviewed_at", models.DateField(blank=True, null=True)),
                ("notes", models.TextField(blank=True, default="")),
                ("batch_id", models.CharField(blank=True, db_index=True, default="", max_length=32)),
                (
                    "parse_status",
                    models.CharField(
                        choices=[
                            ("metadata_only", "Metadata only"),
                            ("pending_extract", "Pending extract"),
                        ],
                        default="metadata_only",
                        max_length=32,
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "customer",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="historical_orders",
                        to="catalog.customer",
                    ),
                ),
            ],
            options={
                "ordering": ["-year", "customer_folder", "order_code"],
            },
        ),
        migrations.CreateModel(
            name="ArchiveFile",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("oss_key", models.CharField(max_length=1024, unique=True)),
                ("original_path", models.TextField(blank=True, default="")),
                ("sha256", models.CharField(blank=True, default="", max_length=64)),
                ("size", models.BigIntegerField(default=0)),
                ("mime", models.CharField(blank=True, default="", max_length=128)),
                (
                    "upload_status",
                    models.CharField(
                        choices=[
                            ("uploaded", "Uploaded"),
                            ("missing", "Missing"),
                            ("pending", "Pending"),
                        ],
                        db_index=True,
                        default="pending",
                        max_length=16,
                    ),
                ),
                (
                    "parse_status",
                    models.CharField(
                        choices=[
                            ("pending", "Pending"),
                            ("metadata_only", "Metadata only"),
                            ("extracted", "Extracted"),
                            ("failed", "Failed"),
                        ],
                        default="metadata_only",
                        max_length=32,
                    ),
                ),
                (
                    "review_status",
                    models.CharField(
                        choices=[
                            ("unreviewed", "Unreviewed"),
                            ("approved", "Approved"),
                            ("rejected", "Rejected"),
                        ],
                        default="unreviewed",
                        max_length=16,
                    ),
                ),
                (
                    "role",
                    models.CharField(
                        choices=[
                            ("primary_quote", "Primary quote"),
                            ("cost", "Cost"),
                            ("other", "Other"),
                        ],
                        db_index=True,
                        default="other",
                        max_length=32,
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "customer",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="archive_files",
                        to="catalog.customer",
                    ),
                ),
                (
                    "historical_order",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="files",
                        to="archive.historicalorder",
                    ),
                ),
            ],
            options={
                "ordering": ["oss_key"],
            },
        ),
        migrations.AddIndex(
            model_name="historicalorder",
            index=models.Index(fields=["customer_folder", "year"], name="archive_his_custome_7f1a2b_idx"),
        ),
        migrations.AddIndex(
            model_name="historicalorder",
            index=models.Index(fields=["order_code", "customer_folder"], name="archive_his_order_c_9c4d1e_idx"),
        ),
        migrations.AddConstraint(
            model_name="historicalorder",
            constraint=models.UniqueConstraint(
                fields=("customer_folder", "order_folder"),
                name="archive_historicalorder_folder_uniq",
            ),
        ),
        migrations.AddIndex(
            model_name="archivefile",
            index=models.Index(fields=["historical_order", "role"], name="archive_arc_histori_3a8f21_idx"),
        ),
        migrations.AddIndex(
            model_name="archivefile",
            index=models.Index(fields=["upload_status", "role"], name="archive_arc_upload__5b2c90_idx"),
        ),
    ]
