from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0026_order_had_delivery_overdue"),
    ]

    operations = [
        migrations.AddField(
            model_name="order",
            name="order_type",
            field=models.CharField(
                choices=[("production", "生产单"), ("sample", "样品单")],
                default="production",
                max_length=20,
            ),
        ),
        migrations.AddIndex(
            model_name="order",
            index=models.Index(fields=["order_type", "current_stage"], name="orders_order_type_stage"),
        ),
    ]
