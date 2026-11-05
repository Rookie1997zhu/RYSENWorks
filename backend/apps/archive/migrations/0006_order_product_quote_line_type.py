from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("archive", "0005_historicalquote_image_oss_key"),
    ]

    operations = [
        migrations.AddField(
            model_name="historicalorder",
            name="product_name",
            field=models.CharField(blank=True, default="", max_length=300),
        ),
        migrations.AddField(
            model_name="historicalquote",
            name="fee_label",
            field=models.CharField(blank=True, default="", max_length=200),
        ),
        migrations.AddField(
            model_name="historicalquote",
            name="line_type",
            field=models.CharField(
                blank=True,
                choices=[
                    ("product", "Product"),
                    ("production", "Production"),
                    ("mold", "Mold"),
                    ("sample", "Sample"),
                    ("jig", "Jig"),
                    ("rework", "Rework"),
                    ("other_fee", "Other fee"),
                ],
                db_index=True,
                default="",
                max_length=16,
            ),
        ),
    ]
