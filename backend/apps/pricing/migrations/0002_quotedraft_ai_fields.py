from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("archive", "0004_rename_historicalquote_indexes"),
        ("pricing", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="quotedraft",
            name="ai_confidence",
            field=models.CharField(blank=True, default="none", max_length=16),
        ),
        migrations.AddField(
            model_name="quotedraft",
            name="ai_payload",
            field=models.JSONField(blank=True, default=dict),
        ),
        migrations.AddField(
            model_name="quotedraft",
            name="ai_rationale",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.AddField(
            model_name="quotedraft",
            name="ai_status",
            field=models.CharField(
                choices=[
                    ("skipped", "Skipped"),
                    ("ok", "OK"),
                    ("blocked", "Blocked"),
                    ("unavailable", "Unavailable"),
                ],
                db_index=True,
                default="skipped",
                max_length=16,
            ),
        ),
        migrations.AddField(
            model_name="quotedraft",
            name="ai_suggested_krw",
            field=models.DecimalField(blank=True, decimal_places=4, max_digits=18, null=True),
        ),
        migrations.AddField(
            model_name="quotedraft",
            name="primary_source_quote",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="quote_drafts_as_primary",
                to="archive.historicalquote",
            ),
        ),
        migrations.AddIndex(
            model_name="quotedraft",
            index=models.Index(fields=["ai_status", "status"], name="pricing_quo_ai_stat_idx"),
        ),
    ]
