from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0024_purchase_sample_price"),
    ]

    operations = [
        migrations.AddField(
            model_name="purchasesamplepricesheet",
            name="image_html",
            field=models.TextField(blank=True, default=""),
        ),
    ]
