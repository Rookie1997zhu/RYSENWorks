from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [("accounting", "0006_split_paid_totals")]

    operations = [
        migrations.RemoveField(model_name="orderledger", name="paid_amount"),
        migrations.RemoveField(model_name="orderledger", name="paid_on"),
    ]
