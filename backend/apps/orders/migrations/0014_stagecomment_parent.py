import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("orders", "0013_stagecomment_mentioned_users"),
    ]

    operations = [
        migrations.AddField(
            model_name="stagecomment",
            name="parent",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="replies",
                to="orders.stagecomment",
            ),
        ),
        migrations.AddIndex(
            model_name="stagecomment",
            index=models.Index(fields=["order", "parent"], name="stagecomment_order_parent"),
        ),
    ]
