import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

CATEGORY_CHOICES = [
    ("rent", "房租水电"), ("sample", "样品费用"), ("defect", "不良替换费用"), ("other", "其他运营费用"),
    ("social", "社保"), ("meal", "伙食费"), ("goods", "货款"),
]


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("accounting", "0007_drop_paid_totals"),
    ]

    operations = [
        migrations.AddField(
            model_name="orderledger", name="cost_override",
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=14, null=True),
        ),
        migrations.AlterField(
            model_name="expense", name="category",
            field=models.CharField(choices=CATEGORY_CHOICES, max_length=10),
        ),
        migrations.AddField(model_name="expense", name="year", field=models.PositiveSmallIntegerField(null=True)),
        migrations.AddField(model_name="expense", name="month", field=models.PositiveSmallIntegerField(null=True)),
        migrations.AddField(
            model_name="expense", name="supplier",
            field=models.CharField(blank=True, default="", max_length=200),
        ),
        migrations.AddField(
            model_name="expense", name="settlement",
            field=models.CharField(blank=True, choices=[("cash", "现结"), ("monthly", "月结")], default="", max_length=10),
        ),
        migrations.AddField(
            model_name="expense", name="note",
            field=models.CharField(blank=True, default="", max_length=200),
        ),
        migrations.AlterField(
            model_name="accountingattachment", name="owner_type",
            field=models.CharField(
                choices=[("order", "收款凭证"), ("payment", "付款凭证"), ("sales", "销售与成本"), ("expense", "费用"),
                         ("pay", "工资"), ("payout", "付款记录")],
                max_length=10,
            ),
        ),
        migrations.CreateModel(
            name="Payout",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("wage_year", models.PositiveSmallIntegerField(blank=True, null=True)),
                ("wage_month", models.PositiveSmallIntegerField(blank=True, null=True)),
                ("paid_on", models.DateField()),
                ("amount", models.DecimalField(decimal_places=2, max_digits=14)),
                ("account", models.CharField(
                    blank=True, choices=[("public", "公账"), ("private", "私账")], default="", max_length=10)),
                ("note", models.CharField(blank=True, default="", max_length=200)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("created_by", models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+",
                    to=settings.AUTH_USER_MODEL)),
                ("expense", models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="payouts",
                    to="accounting.expense")),
            ],
            options={
                "ordering": ["paid_on", "id"],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("expense__isnull", False), ("wage_month__isnull", True), ("wage_year__isnull", True)),
                            models.Q(("expense__isnull", True), ("wage_month__isnull", False), ("wage_year__isnull", False)),
                            _connector="OR",
                        ),
                        name="acc_payout_owner",
                    )
                ],
            },
        ),
    ]
