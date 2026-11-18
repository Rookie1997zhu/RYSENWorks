from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("analytics", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="behaviorevent",
            name="client",
            field=models.CharField(
                choices=[
                    ("web", "Web"),
                    ("miniapp", "小程序"),
                    ("android", "安卓 App"),
                    ("server", "服务端"),
                ],
                default="web",
                max_length=10,
            ),
        ),
    ]
