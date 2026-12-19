from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0029_order_sample_cost_fields"),
        ("ordersheets", "0002_new_format_fields"),
        ("proformas", "0003_new_format_fields"),
        ("logistics", "0003_shipmentphoto"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="DocumentSmartImport",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("target_kind", models.CharField(choices=[("ordersheet", "Ordersheet"), ("proforma", "PI"), ("shipment", "出货单")], max_length=20)),
                ("source_file", models.FileField(upload_to="document_smart_imports/%Y/%m/")),
                ("original_name", models.CharField(blank=True, default="", max_length=255)),
                ("file_sha256", models.CharField(blank=True, db_index=True, default="", max_length=64)),
                ("source_kind", models.CharField(blank=True, choices=[("standard_xlsx", "标准 Excel"), ("hetero_xlsx", "异构 Excel"), ("text_pdf", "文字 PDF"), ("scan_pdf", "扫描 PDF"), ("mixed_pdf", "混合 PDF")], default="", max_length=20)),
                ("status", models.CharField(choices=[("pending", "排队中"), ("processing", "识别中"), ("ready", "待核对"), ("confirmed", "已确认"), ("failed", "失败"), ("cancelled", "已取消")], default="pending", max_length=20)),
                ("error", models.CharField(blank=True, default="", max_length=500)),
                ("preview", models.JSONField(blank=True, default=dict)),
                ("warnings", models.JSONField(blank=True, default=list)),
                ("ai_calls", models.PositiveIntegerField(default=0)),
                ("pair_status", models.CharField(choices=[("not_applicable", "不适用"), ("created", "已创建"), ("skipped_exists", "已有跳过"), ("skipped_permission", "无权限跳过")], default="not_applicable", max_length=32)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("extracted_at", models.DateTimeField(blank=True, null=True)),
                ("confirmed_at", models.DateTimeField(blank=True, null=True)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="document_smart_imports", to=settings.AUTH_USER_MODEL)),
                ("order", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="document_smart_imports", to="orders.order")),
                ("pair_ordersheet", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="paired_smart_imports", to="ordersheets.ordersheet")),
                ("pair_proforma", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="paired_smart_imports", to="proformas.proformainvoice")),
                ("result_ordersheet", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="smart_imports", to="ordersheets.ordersheet")),
                ("result_proforma", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="smart_imports", to="proformas.proformainvoice")),
                ("result_shipment", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="smart_imports", to="logistics.shipment")),
            ],
            options={"ordering": ["-id"]},
        ),
        migrations.AddIndex(
            model_name="documentsmartimport",
            index=models.Index(fields=["order", "target_kind", "status"], name="doc_smart_order_kind_status"),
        ),
    ]
