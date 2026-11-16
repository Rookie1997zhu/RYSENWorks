from django.conf import settings
from django.db import models


class ApprovalRequest(models.Model):
    class FormType(models.TextChoices):
        LEAVE = "leave", "休假申请书"
        SICK_LEAVE = "sick_leave", "病假申请书"
        INCIDENT = "incident", "情况说明书"
        EXPENSE = "expense", "费用支出审批单"
        PROPOSAL = "proposal", "禀议书"
        SUPPLY_PURCHASE = "supply_purchase", "内部采购申请"

    class Status(models.TextChoices):
        PENDING = "pending", "待审批"
        APPROVED = "approved", "已通过"
        REJECTED = "rejected", "已驳回"
        WITHDRAWN = "withdrawn", "已撤回"

    class Half(models.TextChoices):
        AM = "am", "上午"
        PM = "pm", "下午"

    class LeaveCategory(models.TextChoices):
        ANNUAL = "annual", "年休假"
        PERSONAL = "personal", "事假"
        MARRIAGE_FUNERAL = "marriage_funeral", "婚丧假"
        REMOTE = "remote", "居家办公"
        OTHER = "other", "其他"

    form_type = models.CharField(max_length=20, choices=FormType.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    doc_no = models.CharField(max_length=32, unique=True)
    applicant = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="approval_requests",
    )
    title = models.CharField(max_length=200)
    content = models.JSONField(default=dict, blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    start_half = models.CharField(max_length=2, choices=Half.choices, blank=True, default="")
    end_half = models.CharField(max_length=2, choices=Half.choices, blank=True, default="")
    leave_category = models.CharField(max_length=20, choices=LeaveCategory.choices, blank=True, default="")
    leave_days = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="approval_decisions",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_comment = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["applicant", "-created_at"], name="appr_applicant_created"),
            models.Index(fields=["status", "-created_at"], name="appr_status_created"),
            models.Index(fields=["form_type", "start_date"], name="appr_type_start"),
        ]

    def __str__(self):
        return f"{self.doc_no} {self.form_type}"


class ApprovalAttachment(models.Model):
    request = models.ForeignKey(
        ApprovalRequest,
        on_delete=models.CASCADE,
        related_name="attachments",
    )
    file = models.FileField(upload_to="approvals/%Y/%m/")
    original_name = models.CharField(max_length=255, blank=True, default="")
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="approval_attachments",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.original_name or str(self.pk)
