# Generated manually for customer fields + clear existing customers

from django.db import migrations, models


def clear_customers(apps, schema_editor):
    Customer = apps.get_model("catalog", "Customer")
    Customer.objects.all().delete()


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="customer",
            name="address",
            field=models.CharField(blank=True, default="", max_length=500),
        ),
        migrations.AddField(
            model_name="customer",
            name="postal_code",
            field=models.CharField(blank=True, default="", max_length=20),
        ),
        migrations.RunPython(clear_customers, noop_reverse),
    ]
