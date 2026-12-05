from django.db import migrations, models


def backfill_file_size(apps, schema_editor):
    StageAttachment = apps.get_model("orders", "StageAttachment")
    for att in StageAttachment.objects.filter(file_size__isnull=True).exclude(file="").iterator():
        if not att.file:
            continue
        try:
            size = att.file.size
        except Exception:
            continue
        if size is None:
            continue
        StageAttachment.objects.filter(pk=att.pk).update(file_size=size)


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0027_order_order_type"),
    ]

    operations = [
        migrations.AddField(
            model_name="stageattachment",
            name="file_size",
            field=models.BigIntegerField(blank=True, null=True),
        ),
        migrations.RunPython(backfill_file_size, noop_reverse),
    ]
