from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("archive", "0001_initial"),
    ]

    operations = [
        migrations.RenameIndex(
            model_name="archivefile",
            new_name="archive_arc_histori_52eec4_idx",
            old_name="archive_arc_histori_3a8f21_idx",
        ),
        migrations.RenameIndex(
            model_name="archivefile",
            new_name="archive_arc_upload__7e1d6d_idx",
            old_name="archive_arc_upload__5b2c90_idx",
        ),
        migrations.RenameIndex(
            model_name="historicalorder",
            new_name="archive_his_custome_3fc23b_idx",
            old_name="archive_his_custome_7f1a2b_idx",
        ),
        migrations.RenameIndex(
            model_name="historicalorder",
            new_name="archive_his_order_c_63fc5b_idx",
            old_name="archive_his_order_c_9c4d1e_idx",
        ),
    ]
