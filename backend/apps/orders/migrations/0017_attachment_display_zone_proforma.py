from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("orders", "0016_attachment_display_zone_bom"),
    ]

    operations = [
        migrations.AlterField(
            model_name="stageattachment",
            name="display_zone",
            field=models.CharField(
                choices=[
                    ("panel", "文件区"),
                    ("chat", "留言区"),
                    ("bom", "BOM区"),
                    ("proforma", "PI区"),
                ],
                default="panel",
                max_length=20,
            ),
        ),
    ]
