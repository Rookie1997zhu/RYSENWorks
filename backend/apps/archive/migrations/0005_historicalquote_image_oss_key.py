from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("archive", "0004_rename_historicalquote_indexes"),
    ]

    operations = [
        migrations.AddField(
            model_name="historicalquote",
            name="image_oss_key",
            field=models.CharField(blank=True, default="", max_length=500),
        ),
    ]
