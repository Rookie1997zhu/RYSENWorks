from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0006_login_security"),
    ]

    operations = [
        migrations.CreateModel(
            name="RolePermission",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("role", models.CharField(choices=[("admin", "管理员"), ("purchase", "采购"), ("warehouse", "仓库"), ("production", "生产"), ("customer", "客户")], max_length=20)),
                ("code", models.CharField(max_length=64)),
                ("allowed", models.BooleanField(default=False)),
            ],
            options={
                "ordering": ["role", "code"],
            },
        ),
        migrations.AddIndex(
            model_name="rolepermission",
            index=models.Index(fields=["role"], name="accounts_roleperm_role"),
        ),
        migrations.AddConstraint(
            model_name="rolepermission",
            constraint=models.UniqueConstraint(fields=("role", "code"), name="uniq_role_permission_code"),
        ),
    ]
