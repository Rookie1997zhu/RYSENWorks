from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0001_initial"),
        ("accounts", "0003_wechatbinding"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="customer",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="portal_users",
                to="catalog.customer",
            ),
        ),
        migrations.AlterField(
            model_name="user",
            name="role",
            field=models.CharField(
                choices=[
                    ("admin", "管理员"),
                    ("purchase", "采购"),
                    ("warehouse", "仓库"),
                    ("production", "生产"),
                    ("customer", "客户"),
                ],
                default="purchase",
                max_length=20,
            ),
        ),
    ]
