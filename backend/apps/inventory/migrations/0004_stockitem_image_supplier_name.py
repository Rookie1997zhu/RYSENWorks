from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("inventory", "0003_performance_indexes"),
    ]

    operations = [
        migrations.AddField(
            model_name="stockitem",
            name="image",
            field=models.ImageField(blank=True, null=True, upload_to="stock_images/%Y/%m/"),
        ),
        migrations.AddField(
            model_name="stockitem",
            name="supplier_name",
            field=models.CharField(blank=True, default="", max_length=200),
        ),
    ]
