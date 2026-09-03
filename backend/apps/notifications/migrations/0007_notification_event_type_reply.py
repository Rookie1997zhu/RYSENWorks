from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("notifications", "0006_notification_mention_recipient"),
    ]

    operations = [
        migrations.AlterField(
            model_name="notification",
            name="event_type",
            field=models.CharField(
                choices=[
                    ("comment", "留言"),
                    ("upload", "上传附件"),
                    ("advance", "推进阶段"),
                    ("rollback", "回档"),
                    ("mention", "提及"),
                    ("reply", "回复"),
                ],
                max_length=20,
            ),
        ),
    ]
