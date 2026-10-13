from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("orders", "0019_orderdeliverychange"),
    ]

    operations = [
        migrations.CreateModel(
            name="OrderProductionReport",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("work_date", models.DateField()),
                ("completed_qty", models.PositiveIntegerField(default=0)),
                ("defect_qty", models.PositiveIntegerField(default=0)),
                ("remark", models.TextField(blank=True, default="")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "created_by",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="created_production_reports",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "order",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="production_reports",
                        to="orders.order",
                    ),
                ),
            ],
            options={
                "ordering": ["-work_date", "-id"],
            },
        ),
        migrations.AddIndex(
            model_name="orderproductionreport",
            index=models.Index(fields=["order", "work_date"], name="order_prod_report_order_date"),
        ),
    ]
