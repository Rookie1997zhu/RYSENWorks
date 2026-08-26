from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("orders", "0007_stageattachment_preview_pdf"),
    ]

    operations = [
        migrations.CreateModel(
            name="StageFolder",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("stage", models.CharField(choices=[("order", "订单"), ("purchase", "采购"), ("warehouse", "仓库"), ("production", "生产"), ("done", "完成")], max_length=20)),
                ("name", models.CharField(max_length=100)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="created_folders", to=settings.AUTH_USER_MODEL)),
                ("order", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="folders", to="orders.order")),
                ("parent", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="children", to="orders.stagefolder")),
            ],
            options={
                "ordering": ["name", "id"],
            },
        ),
        migrations.AddField(
            model_name="stageattachment",
            name="folder",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="attachments",
                to="orders.stagefolder",
            ),
        ),
        migrations.AlterField(
            model_name="stageattachment",
            name="display_zone",
            field=models.CharField(
                choices=[("panel", "文件区"), ("chat", "留言区")],
                default="panel",
                max_length=20,
            ),
        ),
        migrations.AddConstraint(
            model_name="stagefolder",
            constraint=models.UniqueConstraint(
                fields=("order", "stage", "parent", "name"),
                name="uniq_stage_folder_sibling_name",
            ),
        ),
        migrations.AddConstraint(
            model_name="stagefolder",
            constraint=models.UniqueConstraint(
                fields=("order", "stage", "name"),
                condition=models.Q(parent__isnull=True),
                name="uniq_stage_folder_root_name",
            ),
        ),
    ]
