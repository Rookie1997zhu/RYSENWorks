from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0031_order_cover_thumb"),
    ]

    operations = [
        migrations.AddField(
            model_name="order",
            name="sample_cost",
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True),
        ),
        migrations.AddField(
            model_name="order",
            name="sample_currency",
            field=models.CharField(blank=True, default="CNY", max_length=8),
        ),
        migrations.AddField(
            model_name="order",
            name="sample_shipping_fee",
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True),
        ),
    ]
