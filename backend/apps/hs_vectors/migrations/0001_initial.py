import django.db.models.deletion
from django.db import migrations, models
from pgvector.django import VectorExtension, VectorField


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        VectorExtension(),
        migrations.CreateModel(
            name="HsVectorBatch",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("snapshot_key", models.CharField(max_length=64)),
                ("model_name", models.CharField(max_length=128)),
                ("dimensions", models.PositiveIntegerField(default=768)),
                ("status", models.CharField(default="building", max_length=16)),
                ("row_count", models.PositiveIntegerField(default=0)),
                ("is_current", models.BooleanField(default=False)),
                ("error_message", models.TextField(blank=True, default="")),
                ("started_at", models.DateTimeField(auto_now_add=True)),
                ("finished_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={"ordering": ["-started_at"]},
        ),
        migrations.CreateModel(
            name="HsCodeVector",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("hs_code", models.CharField(max_length=10)),
                ("embedding", VectorField(dimensions=768)),
                ("source_text", models.TextField()),
                (
                    "batch",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="vectors",
                        to="hs_vectors.hsvectorbatch",
                    ),
                ),
            ],
        ),
        migrations.AddIndex(
            model_name="hscodevector",
            index=models.Index(fields=["batch", "hs_code"], name="hs_vector_batch_code"),
        ),
    ]
