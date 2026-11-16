from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0025_purchase_sample_price_image_html"),
    ]

    operations = [
        migrations.AddField(
            model_name="order",
            name="had_delivery_overdue",
            field=models.BooleanField(default=False),
        ),
    ]
