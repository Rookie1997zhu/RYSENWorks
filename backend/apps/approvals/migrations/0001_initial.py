import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("accounts", "0008_user_hire_date"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ApprovalRequest",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "form_type",
                    models.CharField(
                        choices=[
                            ("leave", "休假申请书"),
                            ("sick_leave", "病假申请书"),
                            ("incident", "情况说明书"),
                            ("expense", "费用支出审批单"),
                            ("proposal", "禀议书"),
                        ],
                        max_length=20,
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("pending", "待审批"),
                            ("approved", "已通过"),
                            ("rejected", "已驳回"),
                            ("withdrawn", "已撤回"),
                        ],
                        default="pending",
                        max_length=20,
                    ),
                ),
                ("doc_no", models.CharField(max_length=32, unique=True)),
                ("title", models.CharField(max_length=200)),
                ("content", models.JSONField(blank=True, default=dict)),
                ("amount", models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True)),
                ("start_date", models.DateField(blank=True, null=True)),
                ("end_date", models.DateField(blank=True, null=True)),
                (
                    "start_half",
                    models.CharField(
                        blank=True,
                        choices=[("am", "上午"), ("pm", "下午")],
                        default="",
                        max_length=2,
                    ),
                ),
                (
                    "end_half",
                    models.CharField(
                        blank=True,
                        choices=[("am", "上午"), ("pm", "下午")],
                        default="",
                        max_length=2,
                    ),
                ),
                (
                    "leave_category",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("annual", "年休假"),
                            ("personal", "事假"),
                            ("marriage_funeral", "婚丧假"),
                            ("other", "其他"),
                        ],
                        default="",
                        max_length=20,
                    ),
                ),
                ("leave_days", models.DecimalField(blank=True, decimal_places=1, max_digits=5, null=True)),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("decision_comment", models.TextField(blank=True, default="")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "applicant",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="approval_requests",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "decided_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="approval_decisions",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "ordering": ["-created_at", "-id"],
            },
        ),
        migrations.CreateModel(
            name="ApprovalAttachment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("file", models.FileField(upload_to="approvals/%Y/%m/")),
                ("original_name", models.CharField(blank=True, default="", max_length=255)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "request",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="attachments",
                        to="approvals.approvalrequest",
                    ),
                ),
                (
                    "uploaded_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="approval_attachments",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "ordering": ["id"],
            },
        ),
        migrations.AddIndex(
            model_name="approvalrequest",
            index=models.Index(fields=["applicant", "-created_at"], name="appr_applicant_created"),
        ),
        migrations.AddIndex(
            model_name="approvalrequest",
            index=models.Index(fields=["status", "-created_at"], name="appr_status_created"),
        ),
        migrations.AddIndex(
            model_name="approvalrequest",
            index=models.Index(fields=["form_type", "start_date"], name="appr_type_start"),
        ),
    ]
