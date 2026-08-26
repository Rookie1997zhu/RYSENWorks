# Generated manually for per-customer order sequence

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0003_stageattachment_display_zone"),
        ("catalog", "0002_customer_address_postal_and_clear"),
    ]

    operations = [
        migrations.AddField(
            model_name="order",
            name="customer_seq",
            field=models.PositiveIntegerField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name="order",
            constraint=models.UniqueConstraint(
                fields=("customer", "customer_seq"),
                name="uniq_order_customer_seq",
            ),
        ),
    ]
