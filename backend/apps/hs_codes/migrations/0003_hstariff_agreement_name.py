from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("hs_codes", "0002_product_name_allows_repeated_name_id"),
    ]

    operations = [
        migrations.AddField(
            model_name="hstariff",
            name="agreement_name",
            field=models.CharField(blank=True, default="", max_length=64),
        ),
    ]
