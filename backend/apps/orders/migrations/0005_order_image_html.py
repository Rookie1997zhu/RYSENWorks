# Generated manually for Order.image_html

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0004_order_customer_seq"),
    ]

    operations = [
        migrations.AddField(
            model_name="order",
            name="image_html",
            field=models.TextField(blank=True, default=""),
        ),
    ]
