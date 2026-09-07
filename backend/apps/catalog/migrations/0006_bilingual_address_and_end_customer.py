from django.db import migrations, models


def backfill_bilingual_fields(apps, schema_editor):
    Customer = apps.get_model("catalog", "Customer")
    EndCustomer = apps.get_model("catalog", "EndCustomer")

    for customer in Customer.objects.all().iterator():
        address = (customer.address or "").strip()
        Customer.objects.filter(pk=customer.pk).update(
            address_en=address,
            address_ko="",
            address=address,
        )

    for end in EndCustomer.objects.all().iterator():
        name = (end.name or "").strip()
        address = (end.address or "").strip()
        EndCustomer.objects.filter(pk=end.pk).update(
            name_en=name,
            name_ko="",
            name=name,
            address_en=address,
            address_ko="",
            address=address,
            contact="",
        )


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0005_customer_name_ko_en"),
    ]

    operations = [
        migrations.AddField(
            model_name="customer",
            name="address_en",
            field=models.CharField(blank=True, default="", max_length=500),
        ),
        migrations.AddField(
            model_name="customer",
            name="address_ko",
            field=models.CharField(blank=True, default="", max_length=500),
        ),
        migrations.AddField(
            model_name="endcustomer",
            name="name_en",
            field=models.CharField(blank=True, default="", max_length=200),
        ),
        migrations.AddField(
            model_name="endcustomer",
            name="name_ko",
            field=models.CharField(blank=True, default="", max_length=200),
        ),
        migrations.AddField(
            model_name="endcustomer",
            name="address_en",
            field=models.CharField(blank=True, default="", max_length=500),
        ),
        migrations.AddField(
            model_name="endcustomer",
            name="address_ko",
            field=models.CharField(blank=True, default="", max_length=500),
        ),
        migrations.AddField(
            model_name="endcustomer",
            name="contact",
            field=models.CharField(blank=True, default="", max_length=100),
        ),
        migrations.RunPython(backfill_bilingual_fields, noop_reverse),
    ]
