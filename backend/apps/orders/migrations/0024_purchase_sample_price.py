from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0023_purchase_po_extract"),
    ]

    operations = [
        migrations.CreateModel(
            name="PurchaseSamplePriceSheet",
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
                    "supplier_name",
                    models.CharField(blank=True, default="", max_length=200),
                ),
                ("currency", models.CharField(blank=True, default="", max_length=16)),
                (
                    "payment_term",
                    models.CharField(blank=True, default="", max_length=120),
                ),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "order",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="purchase_sample_price_sheet",
                        to="orders.order",
                    ),
                ),
            ],
            options={
                "ordering": ["-id"],
            },
        ),
        migrations.CreateModel(
            name="PurchaseSamplePriceLine",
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
                    "sheet",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="lines",
                        to="orders.purchasesamplepricesheet",
                    ),
                ),
            ],
            options={
                "ordering": ["line_no", "id"],
            },
        ),
    ]
