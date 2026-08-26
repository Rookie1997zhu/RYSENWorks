from django.db import migrations, models
import django.db.models.deletion


def backfill_name_and_start(apps, schema_editor):
    Order = apps.get_model("orders", "Order")
    for order in Order.objects.all():
        updates = []
        if not order.name:
            order.name = order.order_no
            updates.append("name")
        if order.start_date is None and order.created_at:
            order.start_date = order.created_at.date()
            updates.append("start_date")
        if updates:
            order.save(update_fields=updates)


class Migration(migrations.Migration):
    dependencies = [
        ("orders", "0001_initial"),
        ("catalog", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="order",
            name="name",
            field=models.CharField(blank=True, default="", max_length=200),
        ),
        migrations.AddField(
            model_name="order",
            name="start_date",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="order",
            name="product",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="orders",
                to="catalog.product",
            ),
        ),
        migrations.AlterField(
            model_name="order",
            name="quantity",
            field=models.PositiveIntegerField(blank=True, null=True),
        ),
        migrations.RunPython(backfill_name_and_start, migrations.RunPython.noop),
    ]
