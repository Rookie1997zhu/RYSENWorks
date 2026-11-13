import django.db.models.deletion
from decimal import Decimal
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("orders", "0022_attachment_display_zone_ordersheet"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Ordersheet",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("customer_display", models.CharField(blank=True, default="", max_length=300)),
                ("order_date", models.DateField(blank=True, null=True)),
                ("export_date", models.DateField(blank=True, null=True)),
                ("note", models.CharField(blank=True, default="", max_length=500)),
                ("design_issue", models.TextField(blank=True, default="")),
                (
                    "status",
                    models.CharField(
                        choices=[("draft", "草稿"), ("confirmed", "已确认")],
                        default="draft",
                        max_length=20,
                    ),
                ),
                (
                    "generation_status",
                    models.CharField(
                        choices=[
                            ("idle", "未生成"),
                            ("pending", "排队中"),
                            ("processing", "生成中"),
                            ("done", "已完成"),
                            ("failed", "失败"),
                        ],
                        default="idle",
                        max_length=20,
                    ),
                ),
                ("generation_error", models.CharField(blank=True, default="", max_length=500)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="created_ordersheets",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "order",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="ordersheets",
                        to="orders.order",
                    ),
                ),
            ],
            options={"ordering": ["-id"]},
        ),
        migrations.CreateModel(
            name="OrdersheetImage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("file", models.ImageField(upload_to="ordersheet_images/%Y/%m/")),
                ("width", models.PositiveIntegerField(default=0)),
                ("height", models.PositiveIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "ordersheet",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="images",
                        to="ordersheets.ordersheet",
                    ),
                ),
            ],
            options={"ordering": ["id"]},
        ),
        migrations.CreateModel(
            name="OrdersheetItem",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("line_no", models.PositiveIntegerField(default=1)),
                ("description", models.CharField(blank=True, default="", max_length=300)),
                ("model_no", models.CharField(blank=True, default="", max_length=200)),
                (
                    "quantity",
                    models.DecimalField(decimal_places=4, default=Decimal("0"), max_digits=12),
                ),
                (
                    "spare_quantity",
                    models.DecimalField(decimal_places=4, default=Decimal("0"), max_digits=12),
                ),
                ("note_link", models.CharField(blank=True, default="", max_length=500)),
                (
                    "image",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="items",
                        to="ordersheets.ordersheetimage",
                    ),
                ),
                (
                    "ordersheet",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="items",
                        to="ordersheets.ordersheet",
                    ),
                ),
            ],
            options={"ordering": ["line_no", "id"]},
        ),
    ]
