from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0010_stageattachment_conversion_status"),
    ]

    operations = [
        migrations.AlterField(
            model_name="order",
            name="current_stage",
            field=models.CharField(
                choices=[
                    ("order", "订单"),
                    ("purchase", "采购"),
                    ("warehouse", "仓库"),
                    ("production", "生产"),
                    ("shipping", "出货"),
                    ("done", "完成"),
                ],
                default="order",
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name="stageattachment",
            name="stage",
            field=models.CharField(
                choices=[
                    ("order", "订单"),
                    ("purchase", "采购"),
                    ("warehouse", "仓库"),
                    ("production", "生产"),
                    ("shipping", "出货"),
                    ("done", "完成"),
                ],
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name="stagecomment",
            name="stage",
            field=models.CharField(
                choices=[
                    ("order", "订单"),
                    ("purchase", "采购"),
                    ("warehouse", "仓库"),
                    ("production", "生产"),
                    ("shipping", "出货"),
                    ("done", "完成"),
                ],
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name="stagefolder",
            name="stage",
            field=models.CharField(
                choices=[
                    ("order", "订单"),
                    ("purchase", "采购"),
                    ("warehouse", "仓库"),
                    ("production", "生产"),
                    ("shipping", "出货"),
                    ("done", "完成"),
                ],
                max_length=20,
            ),
        ),
    ]
