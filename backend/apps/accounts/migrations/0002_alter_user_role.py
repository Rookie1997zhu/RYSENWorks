# Generated manually for role choices update

from django.db import migrations, models


def remap_roles(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    User.objects.filter(role="staff").update(role="purchase")


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(remap_roles, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="user",
            name="role",
            field=models.CharField(
                choices=[
                    ("admin", "管理员"),
                    ("purchase", "采购"),
                    ("warehouse", "仓库"),
                    ("production", "生产"),
                ],
                default="purchase",
                max_length=20,
            ),
        ),
    ]
