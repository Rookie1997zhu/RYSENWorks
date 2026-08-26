# Generated manually for performance indexes

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("orders", "0005_order_image_html"),
    ]

    operations = [
        migrations.AddIndex(
            model_name="order",
            index=models.Index(fields=["-created_at"], name="orders_order_created_desc"),
        ),
        migrations.AddIndex(
            model_name="order",
            index=models.Index(fields=["delivery_date"], name="orders_order_delivery_date"),
        ),
    ]
