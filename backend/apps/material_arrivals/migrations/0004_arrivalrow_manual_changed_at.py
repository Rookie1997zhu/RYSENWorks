from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("material_arrivals", "0003_arrivalmanualcomplete"),
    ]

    operations = [
        migrations.AddField(
            model_name="arrivalrow",
            name="manual_changed_at",
            field=models.DateTimeField(blank=True, db_index=True, null=True),
        ),
    ]
