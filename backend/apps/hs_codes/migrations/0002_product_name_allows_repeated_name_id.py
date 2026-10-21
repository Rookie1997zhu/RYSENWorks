from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("hs_codes", "0001_initial"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="hsproductname",
            name="hs_name_code_id",
        ),
        migrations.AlterModelOptions(
            name="hsproductname",
            options={"ordering": ["hs_code", "name_id", "id"]},
        ),
    ]
