import django.db.models.deletion
from django.db import migrations, models


WORK_STAGES = ["order", "purchase", "warehouse", "production", "shipping"]
INTERNAL_ROLES = ["purchase", "warehouse", "production"]
CUSTOMER_ROLE = "customer"


def seed_role_stage_file_permissions(apps, schema_editor):
    RoleStageFilePermission = apps.get_model("accounts", "RoleStageFilePermission")
    rows = []
    for role in INTERNAL_ROLES:
        for stage in WORK_STAGES:
            rows.append(
                RoleStageFilePermission(role=role, stage=stage, can_view=True),
            )
    for stage in WORK_STAGES:
        rows.append(
            RoleStageFilePermission(role=CUSTOMER_ROLE, stage=stage, can_view=False),
        )
    RoleStageFilePermission.objects.bulk_create(rows, ignore_conflicts=True)


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0004_user_customer_role"),
    ]

    operations = [
        migrations.CreateModel(
            name="RoleStageFilePermission",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "role",
                    models.CharField(
                        choices=[
                            ("admin", "管理员"),
                            ("purchase", "采购"),
                            ("warehouse", "仓库"),
                            ("production", "生产"),
                            ("customer", "客户"),
                        ],
                        max_length=20,
                    ),
                ),
                (
                    "stage",
                    models.CharField(
                        choices=[
                            ("order", "订单"),
                            ("purchase", "采购"),
                            ("warehouse", "仓库"),
                            ("production", "生产"),
                            ("shipping", "出货"),
                        ],
                        max_length=20,
                    ),
                ),
                ("can_view", models.BooleanField(default=True)),
            ],
            options={
                "ordering": ["role", "stage"],
            },
        ),
        migrations.AddConstraint(
            model_name="rolestagefilepermission",
            constraint=models.UniqueConstraint(fields=("role", "stage"), name="uniq_role_stage_file_perm"),
        ),
        migrations.RunPython(seed_role_stage_file_permissions, migrations.RunPython.noop),
    ]
