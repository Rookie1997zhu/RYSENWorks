from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0004_end_customer"),
        ("orders", "0011_order_stage_shipping"),
    ]

    operations = [
        migrations.AddField(
            model_name="order",
            name="end_customer",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="orders",
                to="catalog.endcustomer",
            ),
        ),
        migrations.AddField(
            model_name="order",
            name="requirement",
            field=models.TextField(blank=True, default=""),
        ),
    ]
