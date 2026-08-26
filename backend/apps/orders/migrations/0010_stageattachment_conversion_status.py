from django.db import migrations, models


def backfill_conversion_status(apps, schema_editor):
    StageAttachment = apps.get_model("orders", "StageAttachment")
    StageAttachment.objects.exclude(preview_pdf="").exclude(preview_pdf__isnull=True).update(
        conversion_status="done"
    )


def reverse_backfill(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0009_stageattachment_folder_cascade"),
    ]

    operations = [
        migrations.AddField(
            model_name="stageattachment",
            name="conversion_status",
            field=models.CharField(
                choices=[
                    ("not_required", "无需转换"),
                    ("pending", "待转换"),
                    ("processing", "转换中"),
                    ("done", "已完成"),
                    ("failed", "转换失败"),
                ],
                default="not_required",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="stageattachment",
            name="conversion_error",
            field=models.CharField(blank=True, default="", max_length=500),
        ),
        migrations.RunPython(backfill_conversion_status, reverse_backfill),
    ]
