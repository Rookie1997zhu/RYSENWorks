from django.db import models
from pgvector.django import VectorField


class HsVectorBatch(models.Model):
    snapshot_key = models.CharField(max_length=64)
    model_name = models.CharField(max_length=128)
    dimensions = models.PositiveIntegerField(default=768)
    status = models.CharField(max_length=16, default="building")
    row_count = models.PositiveIntegerField(default=0)
    is_current = models.BooleanField(default=False)
    error_message = models.TextField(blank=True, default="")
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-started_at"]


class HsCodeVector(models.Model):
    batch = models.ForeignKey(HsVectorBatch, on_delete=models.CASCADE, related_name="vectors")
    hs_code = models.CharField(max_length=10)
    embedding = VectorField(dimensions=768)
    source_text = models.TextField()

    class Meta:
        indexes = [
            models.Index(fields=["batch", "hs_code"], name="hs_vector_batch_code"),
        ]
