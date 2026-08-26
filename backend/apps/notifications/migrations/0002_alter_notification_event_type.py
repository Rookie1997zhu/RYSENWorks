from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("notifications", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="notification",
            name="event_type",
            field=models.CharField(
                choices=[("comment", "留言"), ("upload", "上传附件"), ("advance", "推进阶段")],
                max_length=20,
            ),
        ),
    ]
