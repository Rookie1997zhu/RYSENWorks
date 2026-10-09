from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("material_arrivals", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="arrivalimport",
            name="removed_rows",
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.AddField(
            model_name="arrivalimport",
            name="removed_truncated",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="arrivalrow",
            name="change_kind",
            field=models.CharField(blank=True, default="", max_length=16),
        ),
        migrations.AddField(
            model_name="arrivalrow",
            name="previous_values",
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
