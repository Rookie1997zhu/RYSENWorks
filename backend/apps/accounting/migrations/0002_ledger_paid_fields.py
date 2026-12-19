from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("accounting", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="orderledger",
            name="paid_amount",
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=14, null=True),
        ),
        migrations.AddField(
            model_name="orderledger",
            name="paid_on",
            field=models.DateField(blank=True, null=True),
        ),
    ]
