from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0030_document_smart_import"),
        ("orders", "0031_order_cover_thumb"),
    ]

    operations = [
        migrations.AlterField(
            model_name="documentsmartimport",
            name="pair_status",
            field=models.CharField(
                choices=[
                    ("not_applicable", "不适用"),
                    ("created", "已创建"),
                    ("overwritten", "已覆盖"),
                    ("skipped_exists", "已有跳过"),
                    ("skipped_permission", "无权限跳过"),
                ],
                default="not_applicable",
                max_length=32,
            ),
        ),
    ]
