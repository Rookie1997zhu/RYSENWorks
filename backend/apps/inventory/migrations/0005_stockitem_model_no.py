from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("inventory", "0004_stockitem_image_supplier_name"),
    ]

    operations = [
        migrations.AddField(
            model_name="stockitem",
            name="model_no",
            field=models.CharField(blank=True, default="", max_length=200),
        ),
    ]
