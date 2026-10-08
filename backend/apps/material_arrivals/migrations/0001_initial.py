import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ArrivalImport",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("file_name", models.CharField(max_length=255)),
                ("source_file", models.FileField(blank=True, upload_to="arrival_imports/%Y/%m/")),
                ("sheet_name", models.CharField(max_length=100)),
                ("row_count", models.PositiveIntegerField(default=0)),
                ("added_count", models.PositiveIntegerField(default=0)),
                ("updated_count", models.PositiveIntegerField(default=0)),
                ("removed_count", models.PositiveIntegerField(default=0)),
                ("changed_count", models.PositiveIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "actor",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="arrival_imports",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={"ordering": ["-id"]},
        ),
        migrations.CreateModel(
            name="ArrivalRow",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("customer_order_no", models.CharField(blank=True, default="", max_length=64)),
                ("po_no", models.CharField(blank=True, default="", max_length=64)),
                ("order_date", models.DateField(blank=True, null=True)),
                ("part_name", models.CharField(blank=True, default="", max_length=200)),
                ("specification", models.TextField(blank=True, default="")),
                ("unit_price", models.DecimalField(blank=True, decimal_places=6, max_digits=14, null=True)),
                ("total_price", models.DecimalField(blank=True, decimal_places=6, max_digits=16, null=True)),
                ("order_qty", models.DecimalField(blank=True, decimal_places=4, max_digits=14, null=True)),
                ("delivered_qty", models.DecimalField(blank=True, decimal_places=4, max_digits=14, null=True)),
                ("delay_qty", models.DecimalField(blank=True, decimal_places=4, max_digits=14, null=True)),
                ("plan_date", models.DateField(blank=True, null=True)),
                ("supplier", models.CharField(blank=True, default="", max_length=200)),
                ("row_no", models.PositiveIntegerField()),
                (
                    "status",
                    models.CharField(
                        choices=[("complete", "已到齐"), ("partial", "部分到货"), ("pending", "未到货")],
                        default="pending",
                        max_length=16,
                    ),
                ),
                (
                    "changed_import",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="changed_rows",
                        to="material_arrivals.arrivalimport",
                    ),
                ),
            ],
            options={
                "ordering": ["row_no", "id"],
                "indexes": [
                    models.Index(fields=["customer_order_no"], name="arrival_customer_order"),
                    models.Index(fields=["po_no"], name="arrival_po_no"),
                    models.Index(fields=["part_name"], name="arrival_part_name"),
                    models.Index(fields=["supplier"], name="arrival_supplier"),
                    models.Index(fields=["status"], name="arrival_status"),
                    models.Index(fields=["changed_import"], name="arrival_changed_import"),
                ],
            },
        ),
        migrations.CreateModel(
            name="ArrivalReadState",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("seen_at", models.DateTimeField(blank=True, null=True)),
                (
                    "last_seen_import",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="seen_by",
                        to="material_arrivals.arrivalimport",
                    ),
                ),
                (
                    "user",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="arrival_read_state",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
        ),
    ]
