from decimal import Decimal

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("boms", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="bomitem",
            name="group_label",
            field=models.CharField(blank=True, default="", max_length=64),
        ),
        migrations.AddField(
            model_name="bomitem",
            name="level",
            field=models.PositiveSmallIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="bomitem",
            name="type1",
            field=models.CharField(blank=True, default="", max_length=100),
        ),
        migrations.AddField(
            model_name="bomitem",
            name="type_note",
            field=models.CharField(blank=True, default="", max_length=100),
        ),
        migrations.AddField(
            model_name="bomitem",
            name="official_vendor",
            field=models.CharField(blank=True, default="", max_length=200),
        ),
        migrations.AddField(
            model_name="bomitem",
            name="quantity_formula",
            field=models.CharField(blank=True, default="", max_length=200),
        ),
        migrations.AddField(
            model_name="bomitem",
            name="unit_price_formula",
            field=models.CharField(blank=True, default="", max_length=200),
        ),
        migrations.AlterField(
            model_name="bomitem",
            name="row_type",
            field=models.CharField(
                choices=[
                    ("group", "分组"),
                    ("product", "产品"),
                    ("item", "明细"),
                ],
                default="item",
                max_length=10,
            ),
        ),
        migrations.AlterField(
            model_name="bomitem",
            name="quantity",
            field=models.DecimalField(
                decimal_places=6, default=Decimal("0"), max_digits=14
            ),
        ),
        migrations.AlterField(
            model_name="bomitem",
            name="unit_price",
            field=models.DecimalField(
                decimal_places=6, default=Decimal("0"), max_digits=14
            ),
        ),
        migrations.AlterField(
            model_name="bomitem",
            name="amount",
            field=models.DecimalField(
                decimal_places=6, default=Decimal("0"), max_digits=16
            ),
        ),
    ]
