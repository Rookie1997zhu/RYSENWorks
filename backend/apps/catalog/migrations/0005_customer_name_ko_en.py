from django.db import migrations, models


def backfill_bilingual_names(apps, schema_editor):
    Customer = apps.get_model("catalog", "Customer")
    for customer in Customer.objects.all().iterator():
        name = (customer.name or "").strip()
        Customer.objects.filter(pk=customer.pk).update(name_en=name, name_ko="")


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0004_end_customer"),
    ]

    operations = [
        migrations.AddField(
            model_name="customer",
            name="name_en",
            field=models.CharField(blank=True, default="", max_length=200),
        ),
        migrations.AddField(
            model_name="customer",
            name="name_ko",
            field=models.CharField(blank=True, default="", max_length=200),
        ),
        migrations.RunPython(backfill_bilingual_names, noop_reverse),
    ]
