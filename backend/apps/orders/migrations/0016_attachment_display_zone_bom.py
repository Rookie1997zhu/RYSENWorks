from django.db import migrations, models


def forwards_move_generated_bom_docs(apps, schema_editor):
    StageAttachment = apps.get_model("orders", "StageAttachment")
    StageAttachment.objects.filter(
        stage="purchase",
        display_zone="panel",
        original_name__contains="[bom:",
    ).update(display_zone="bom")


def backwards_move_generated_bom_docs(apps, schema_editor):
    StageAttachment = apps.get_model("orders", "StageAttachment")
    StageAttachment.objects.filter(
        stage="purchase",
        display_zone="bom",
        original_name__contains="[bom:",
    ).update(display_zone="panel")


class Migration(migrations.Migration):
    dependencies = [
        ("orders", "0015_ordermilestone"),
    ]

    operations = [
        migrations.AlterField(
            model_name="stageattachment",
            name="display_zone",
            field=models.CharField(
                choices=[
                    ("panel", "文件区"),
                    ("chat", "留言区"),
                    ("bom", "BOM区"),
                ],
                default="panel",
                max_length=20,
            ),
        ),
        migrations.RunPython(forwards_move_generated_bom_docs, backwards_move_generated_bom_docs),
    ]
