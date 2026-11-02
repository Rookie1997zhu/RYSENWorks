from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("archive", "0003_historicalquote_parse_status"),
    ]

    operations = [
        migrations.RenameIndex(
            model_name="historicalquote",
            new_name="archive_his_histori_5bd5ed_idx",
            old_name="archive_his_histori_8f2a1c_idx",
        ),
        migrations.RenameIndex(
            model_name="historicalquote",
            new_name="archive_his_source__049bd4_idx",
            old_name="archive_his_source__4c9e2b_idx",
        ),
        migrations.RenameIndex(
            model_name="historicalquote",
            new_name="archive_his_extract_1b91ef_idx",
            old_name="archive_his_extract_1a7d3e_idx",
        ),
    ]
