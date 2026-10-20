from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def legacyFinishedInspectedQty(completed_qty, defect_qty):
    completed = int(completed_qty or 0)
    defect = int(defect_qty or 0)
    if completed < defect:
        return defect
    return completed


def copy_defects_to_inspections(apps, schema_editor):
    Report = apps.get_model("orders", "OrderProductionReport")
    Inspection = apps.get_model("orders", "OrderQualityInspection")
    for report in Report.objects.filter(defect_qty__gt=0).iterator():
        Inspection.objects.create(
            order_id=report.order_id,
            work_date=report.work_date,
            kind="finished",
            part_name="",
            inspected_qty=legacyFinishedInspectedQty(report.completed_qty, report.defect_qty),
            defect_qty=report.defect_qty,
            remark=report.remark or "",
            created_by_id=report.created_by_id,
        )


def restore_defects_to_reports(apps, schema_editor):
    Report = apps.get_model("orders", "OrderProductionReport")
    Inspection = apps.get_model("orders", "OrderQualityInspection")
    used_ids = set()
    for report in Report.objects.order_by("id").iterator():
        expected_remark = report.remark or ""
        match = (
            Inspection.objects.filter(
                order_id=report.order_id,
                kind="finished",
                work_date=report.work_date,
                remark=expected_remark,
                part_name="",
            )
            .exclude(pk__in=used_ids)
            .order_by("id")
            .first()
        )
        if match is None:
            continue
        if match.inspected_qty != legacyFinishedInspectedQty(report.completed_qty, match.defect_qty):
            continue
        report.defect_qty = match.defect_qty
        report.save(update_fields=["defect_qty"])
        used_ids.add(match.pk)
        match.delete()


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("orders", "0020_orderproductionreport"),
    ]

    operations = [
        migrations.CreateModel(
            name="OrderQualityInspection",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("work_date", models.DateField()),
                (
                    "kind",
                    models.CharField(
                        choices=[("incoming", "来料质检"), ("finished", "成品质检")],
                        max_length=16,
                    ),
                ),
                ("part_name", models.CharField(blank=True, default="", max_length=200)),
                ("inspected_qty", models.PositiveIntegerField(blank=True, null=True)),
                ("defect_qty", models.PositiveIntegerField(default=0)),
                ("remark", models.TextField(blank=True, default="")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "created_by",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="created_quality_inspections",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "order",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="quality_inspections",
                        to="orders.order",
                    ),
                ),
            ],
            options={
                "ordering": ["-work_date", "-id"],
            },
        ),
        migrations.AddIndex(
            model_name="orderqualityinspection",
            index=models.Index(fields=["order", "work_date"], name="order_qc_inspect_order_date"),
        ),
        migrations.RunPython(copy_defects_to_inspections, restore_defects_to_reports),
        migrations.RemoveField(
            model_name="orderproductionreport",
            name="defect_qty",
        ),
    ]
