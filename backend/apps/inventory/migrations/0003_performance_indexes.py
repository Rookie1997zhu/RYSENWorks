from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("inventory", "0002_stockitem_shelf_location_stockitem_specification"),
    ]

    operations = [
        migrations.AddIndex(
            model_name="stockmovement",
            index=models.Index(fields=["product", "-created_at"], name="stockmv_product_created"),
        ),
    ]
