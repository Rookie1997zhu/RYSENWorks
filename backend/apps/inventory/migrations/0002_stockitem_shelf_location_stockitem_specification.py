from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("inventory", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="stockitem",
            name="shelf_location",
            field=models.CharField(blank=True, default="", max_length=200),
        ),
        migrations.AddField(
            model_name="stockitem",
            name="specification",
            field=models.CharField(blank=True, default="", max_length=200),
        ),
    ]
