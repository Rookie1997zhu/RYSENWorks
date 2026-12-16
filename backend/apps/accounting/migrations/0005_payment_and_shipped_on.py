from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("accounting", "0004_drop_payment"),
        ("orders", "0033_stage_file_names"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Payment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("paid_on", models.DateField(blank=True, null=True)),
                ("amount", models.DecimalField(decimal_places=2, max_digits=14)),
                ("note", models.CharField(blank=True, default="", max_length=200)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "order",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT, related_name="payments", to="orders.order"
                    ),
                ),
            ],
            options={"ordering": ["paid_on", "id"]},
        ),
        migrations.AddField(
            model_name="orderledger",
            name="shipped_on",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="accountingattachment",
            name="owner_type",
            field=models.CharField(
                choices=[
                    ("order", "收款凭证"), ("payment", "付款凭证"), ("sales", "销售与成本"),
                    ("expense", "费用"), ("pay", "工资"),
                ],
                max_length=10,
            ),
        ),
    ]
