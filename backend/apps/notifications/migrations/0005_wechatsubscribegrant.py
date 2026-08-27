from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("notifications", "0004_performance_indexes"),
    ]

    operations = [
        migrations.CreateModel(
            name="WechatSubscribeGrant",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "template_key",
                    models.CharField(
                        choices=[
                            ("comment", "留言"),
                            ("upload", "上传附件"),
                            ("advance", "推进阶段"),
                        ],
                        max_length=20,
                    ),
                ),
                ("remaining", models.PositiveIntegerField(default=0)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="wechat_subscribe_grants",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "indexes": [
                    models.Index(fields=["user", "template_key"], name="wxsub_user_key"),
                ],
                "unique_together": {("user", "template_key")},
            },
        ),
    ]
