from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0006_performance_indexes"),
    ]

    operations = [
        migrations.AddField(
            model_name="stageattachment",
            name="preview_pdf",
            field=models.FileField(blank=True, null=True, upload_to="stage_previews/%Y/%m/"),
        ),
    ]
