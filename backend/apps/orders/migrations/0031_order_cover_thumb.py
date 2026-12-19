from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0028_stageattachment_file_size"),
    ]

    operations = [
        migrations.AddField(
            model_name="order",
            name="cover_thumb",
            field=models.CharField(blank=True, default="", max_length=512),
        ),
    ]
