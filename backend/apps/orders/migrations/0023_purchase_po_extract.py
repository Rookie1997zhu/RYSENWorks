from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("orders", "0022_attachment_display_zone_ordersheet"),
    ]

    operations = [
        migrations.CreateModel(
            name="PurchasePoExtract",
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
                ("file_sha256", models.CharField(db_index=True, max_length=64)),
                ("po_no", models.CharField(blank=True, default="", max_length=80)),
                (
                    "supplier_name",
                    models.CharField(blank=True, default="", max_length=200),
                ),
                ("effective_date", models.DateField(blank=True, null=True)),
                ("currency", models.CharField(blank=True, default="", max_length=16)),
                (
                    "payment_term",
                    models.CharField(blank=True, default="", max_length=120),
                ),
                ("pr_no", models.CharField(blank=True, default="", max_length=80)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("pending", "排队中"),
                            ("processing", "提取中"),
                            ("done", "已完成"),
                            ("failed", "失败"),
                            ("skipped_duplicate", "重复跳过"),
                        ],
                        default="pending",
                        max_length=20,
                    ),
                ),
                ("error", models.CharField(blank=True, default="", max_length=500)),
                ("extracted_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "attachment",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="purchase_po_extract",
                        to="orders.stageattachment",
                    ),
                ),
                (
                    "order",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="purchase_po_extracts",
                        to="orders.order",
                    ),
                ),
            ],
            options={
                "ordering": ["-id"],
            },
        ),
        migrations.CreateModel(
            name="PurchasePoLine",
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
                ("line_no", models.PositiveIntegerField(default=1)),
                ("product", models.CharField(blank=True, default="", max_length=300)),
                (
                    "description",
                    models.CharField(blank=True, default="", max_length=500),
                ),
                ("attr_text", models.CharField(blank=True, default="", max_length=200)),
                (
                    "supplier_pn",
                    models.CharField(blank=True, default="", max_length=120),
                ),
                ("unit", models.CharField(blank=True, default="", max_length=40)),
                (
                    "quantity",
                    models.DecimalField(
                        blank=True, decimal_places=4, max_digits=14, null=True
                    ),
                ),
                (
                    "unit_price",
                    models.DecimalField(
                        blank=True, decimal_places=6, max_digits=14, null=True
                    ),
                ),
                (
                    "amount",
                    models.DecimalField(
                        blank=True, decimal_places=4, max_digits=16, null=True
                    ),
                ),
                ("delivery_date", models.DateField(blank=True, null=True)),
                (
                    "extract",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="lines",
                        to="orders.purchasepoextract",
                    ),
                ),
            ],
            options={
                "ordering": ["line_no", "id"],
            },
        ),
        migrations.AddIndex(
            model_name="purchasepoextract",
            index=models.Index(
                fields=["order", "file_sha256"], name="purchase_po_order_sha"
            ),
        ),
    ]
