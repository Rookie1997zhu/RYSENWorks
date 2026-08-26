from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0002_order_name_start_date"),
    ]

    operations = [
        migrations.AddField(
            model_name="stageattachment",
            name="display_zone",
            field=models.CharField(
                choices=[("panel", "附件区"), ("chat", "留言区")],
                default="panel",
                max_length=20,
            ),
        ),
    ]
