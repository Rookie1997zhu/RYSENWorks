"""年假额度、请假天数、单号与状态流转。"""

from __future__ import annotations

import os
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils import timezone

from apps.approvals.models import ApprovalAttachment, ApprovalRequest

User = get_user_model()

LEAVE_QUOTA = Decimal("12")
MAX_ATTACHMENTS = 9
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".pdf", ".heic", ".heif"}

DEFAULT_TITLES = {
    ApprovalRequest.FormType.LEAVE: "休假申请书",
    ApprovalRequest.FormType.SICK_LEAVE: "病假申请书",
    ApprovalRequest.FormType.EXPENSE: "费用支出审批单",
    ApprovalRequest.FormType.SUPPLY_PURCHASE: "内部采购申请",
}

DOC_PREFIX = {
    ApprovalRequest.FormType.LEAVE: "QJ",
    ApprovalRequest.FormType.SICK_LEAVE: "BJ",
    ApprovalRequest.FormType.INCIDENT: "SM",
    ApprovalRequest.FormType.EXPENSE: "ZC",
    ApprovalRequest.FormType.PROPOSAL: "BY",
    ApprovalRequest.FormType.SUPPLY_PURCHASE: "NG",
}

AMOUNT_FORM_TYPES = {
    ApprovalRequest.FormType.EXPENSE,
    ApprovalRequest.FormType.PROPOSAL,
    ApprovalRequest.FormType.SUPPLY_PURCHASE,
}

DATE_FORM_TYPES = {
    ApprovalRequest.FormType.LEAVE,
    ApprovalRequest.FormType.SICK_LEAVE,
}


class ApprovalError(Exception):
    def __init__(self, code, message, status=400, errors=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.errors = errors


def eligibleDate(hire_date: date | None) -> date | None:
    """入职满 1 年再加 1 天。2 月 29 日入职时周年日落到 2 月 28 日。"""
    if not hire_date:
        return None
    try:
        anniversary = hire_date.replace(year=hire_date.year + 1)
    except ValueError:
        anniversary = hire_date.replace(year=hire_date.year + 1, day=28)
    return anniversary + timedelta(days=1)


def quotaForYear(hire_date: date | None, year: int) -> Decimal:
    eligible = eligibleDate(hire_date)
    if eligible is None or eligible.year > year:
        return Decimal("0")
    return LEAVE_QUOTA


def countLeaveDays(start: date, end: date, start_half: str, end_half: str) -> Decimal:
    """自然日天数。开始日下午、结束日上午各扣 0.5。周末与法定休息日同样计入。"""
    if end < start:
        return Decimal("0")
    total = Decimal((end - start).days + 1)
    if start_half == ApprovalRequest.Half.PM:
        total -= Decimal("0.5")
    if end_half == ApprovalRequest.Half.AM:
        total -= Decimal("0.5")
    if total < 0:
        return Decimal("0")
    return total


def countsAgainstLeaveQuota(leave_category: str | None) -> bool:
    """居家办公不占用年假额度。"""
    return leave_category != ApprovalRequest.LeaveCategory.REMOTE


def usedLeaveDays(user, year: int, exclude_id: int | None = None) -> Decimal:
    """跨年休假整段计入开始日期所在年度；居家办公不计入。"""
    qs = ApprovalRequest.objects.filter(
        applicant=user,
        form_type=ApprovalRequest.FormType.LEAVE,
        status__in=[ApprovalRequest.Status.PENDING, ApprovalRequest.Status.APPROVED],
        start_date__year=year,
    ).exclude(leave_category=ApprovalRequest.LeaveCategory.REMOTE)
    if exclude_id:
        qs = qs.exclude(pk=exclude_id)
    total = qs.aggregate(total=Sum("leave_days"))["total"]
    return total or Decimal("0")


def leaveBalance(user, year: int | None = None, exclude_id: int | None = None) -> dict:
    year = year or timezone.localdate().year
    eligible = eligibleDate(user.hire_date)
    total = quotaForYear(user.hire_date, year)
    used = usedLeaveDays(user, year, exclude_id=exclude_id)
    remaining = total - used
    if remaining < 0:
        remaining = Decimal("0")
    one = Decimal("0.1")
    total = total.quantize(one)
    used = used.quantize(one)
    remaining = remaining.quantize(one)
    return {
        "year": year,
        "hire_date": user.hire_date,
        "eligible_date": eligible,
        "total": total,
        "used": used,
        "remaining": remaining,
    }


def assertLeaveAllowed(
    user,
    start: date,
    days: Decimal,
    exclude_id: int | None = None,
    leave_category: str | None = None,
) -> None:
    if not countsAgainstLeaveQuota(leave_category):
        return
    eligible = eligibleDate(user.hire_date)
    if eligible is None or start < eligible:
        raise ApprovalError(
            "APPROVAL_LEAVE_NOT_ELIGIBLE",
            "尚未达到年假起算日（入职满 1 年零 1 天）",
            errors={"start_date": ["尚未达到年假起算日"]},
        )
    balance = leaveBalance(user, start.year, exclude_id=exclude_id)
    if days > balance["remaining"]:
        raise ApprovalError(
            "APPROVAL_LEAVE_BALANCE_INSUFFICIENT",
            f"超出当年剩余年假 {balance['remaining']} 天",
            errors={
                "leave_days": [f"超出当年剩余年假 {balance['remaining']} 天"],
                "remaining": str(balance["remaining"]),
            },
        )


def resolveLeaveDays(start: date, end: date, start_half: str, end_half: str) -> Decimal:
    if end < start:
        raise ApprovalError("APPROVAL_LEAVE_DAYS_INVALID", "结束日期不能早于开始日期", errors={"end_date": ["结束日期不能早于开始日期"]})
    if start == end and start_half == ApprovalRequest.Half.PM and end_half == ApprovalRequest.Half.AM:
        raise ApprovalError("APPROVAL_LEAVE_DAYS_INVALID", "同一天不能先下午后上午", errors={"end_half": ["同一天不能先下午后上午"]})
    return countLeaveDays(start, end, start_half, end_half)


def nextDocNo(form_type: str, day: date | None = None) -> str:
    day = day or timezone.localdate()
    prefix = f"{DOC_PREFIX[form_type]}-{day:%Y%m%d}-"
    last = (
        ApprovalRequest.objects.select_for_update()
        .filter(doc_no__startswith=prefix)
        .order_by("-doc_no")
        .first()
    )
    seq = 1
    if last:
        try:
            seq = int(last.doc_no.rsplit("-", 1)[-1]) + 1
        except ValueError:
            seq = 1
    return f"{prefix}{seq:03d}"


def validateUpload(upload) -> None:
    name = os.path.basename(getattr(upload, "name", "") or "")
    ext = os.path.splitext(name)[1].lower()
    content_type = (getattr(upload, "content_type", "") or "").lower()
    type_ok = content_type.startswith("image/") or content_type == "application/pdf" or ext in ALLOWED_EXTENSIONS
    if not type_ok or (ext and ext not in ALLOWED_EXTENSIONS and not content_type.startswith("image/")):
        raise ApprovalError("APPROVAL_ATTACHMENT_TYPE", "仅支持图片或 PDF")
    if ext and ext not in ALLOWED_EXTENSIONS:
        raise ApprovalError("APPROVAL_ATTACHMENT_TYPE", "仅支持图片或 PDF")
    size = getattr(upload, "size", 0) or 0
    if size > MAX_ATTACHMENT_BYTES:
        raise ApprovalError("APPROVAL_ATTACHMENT_TOO_LARGE", "单个附件不能超过 10MB")


def _saveAttachments(approval, uploads, user) -> None:
    existing = approval.attachments.count()
    if existing + len(uploads) > MAX_ATTACHMENTS:
        raise ApprovalError("APPROVAL_ATTACHMENT_LIMIT", f"每张单据最多 {MAX_ATTACHMENTS} 个附件")
    for upload in uploads:
        validateUpload(upload)
        ApprovalAttachment.objects.create(
            request=approval,
            file=upload,
            original_name=os.path.basename(upload.name or "")[:255],
            uploaded_by=user,
        )


def _applyPayload(approval: ApprovalRequest, payload: dict) -> None:
    approval.form_type = payload["form_type"]
    approval.title = payload["title"]
    approval.content = payload["content"]
    approval.amount = payload.get("amount")
    approval.start_date = payload.get("start_date")
    approval.end_date = payload.get("end_date")
    approval.start_half = payload.get("start_half") or ""
    approval.end_half = payload.get("end_half") or ""
    approval.leave_category = payload.get("leave_category") or ""
    approval.leave_days = payload.get("leave_days")


def preparePayload(payload: dict) -> dict:
    """补齐请假天数与金额。调用方需已通过序列化器。"""
    form_type = payload["form_type"]
    if form_type in DATE_FORM_TYPES:
        days = resolveLeaveDays(
            payload["start_date"],
            payload["end_date"],
            payload["start_half"],
            payload["end_half"],
        )
        payload["leave_days"] = days
        payload["leave_category"] = payload["content"].get("leave_category", "")
    else:
        payload["start_date"] = None
        payload["end_date"] = None
        payload["start_half"] = ""
        payload["end_half"] = ""
        payload["leave_category"] = ""
        payload["leave_days"] = None
    if form_type not in AMOUNT_FORM_TYPES:
        payload["amount"] = payload["content"].get("loss_amount") if form_type == ApprovalRequest.FormType.INCIDENT else None
    return payload


def canDecideApproval(user, approval: ApprovalRequest) -> bool:
    """管理员可审全部；采购仅可审内部采购。"""
    role = getattr(user, "role", None)
    if role == "admin":
        return True
    if role == "purchase" and approval.form_type == ApprovalRequest.FormType.SUPPLY_PURCHASE:
        return True
    return False


def createApproval(applicant, payload: dict, uploads: list) -> ApprovalRequest:
    payload = preparePayload(payload)
    form_type = payload["form_type"]
    if form_type == ApprovalRequest.FormType.EXPENSE and not uploads:
        raise ApprovalError("APPROVAL_ATTACHMENT_REQUIRED", "费用支出审批单至少上传 1 张票据照片", errors={"files": ["请上传票据照片"]})
    for upload in uploads:
        validateUpload(upload)

    last_error = None
    for _attempt in range(2):
        try:
            with transaction.atomic():
                locked = User.objects.select_for_update().get(pk=applicant.pk)
                if form_type == ApprovalRequest.FormType.LEAVE:
                    assertLeaveAllowed(
                        locked,
                        payload["start_date"],
                        payload["leave_days"],
                        leave_category=payload.get("leave_category") or "",
                    )
                approval = ApprovalRequest(
                    applicant=locked,
                    status=ApprovalRequest.Status.PENDING,
                    doc_no=nextDocNo(form_type),
                )
                _applyPayload(approval, payload)
                approval.save()
                _saveAttachments(approval, uploads, locked)
                return approval
        except IntegrityError as exc:
            last_error = exc
            continue
    raise ApprovalError("APPROVAL_DOC_NO_CONFLICT", "单号生成冲突，请重试", status=409) from last_error


def updateApproval(approval: ApprovalRequest, actor, payload: dict) -> ApprovalRequest:
    if approval.applicant_id != actor.id:
        raise ApprovalError("NOT_FOUND", "单据不存在", status=404)
    if approval.status not in (ApprovalRequest.Status.PENDING, ApprovalRequest.Status.REJECTED):
        raise ApprovalError("APPROVAL_STATUS_INVALID", "当前状态不可修改", status=409)
    payload["form_type"] = approval.form_type
    payload = preparePayload(payload)
    if approval.form_type == ApprovalRequest.FormType.EXPENSE and approval.attachments.count() < 1:
        raise ApprovalError("APPROVAL_ATTACHMENT_REQUIRED", "费用支出审批单至少保留 1 张票据照片", errors={"files": ["请上传票据照片"]})
    with transaction.atomic():
        locked_user = User.objects.select_for_update().get(pk=actor.pk)
        locked = ApprovalRequest.objects.select_for_update().get(pk=approval.pk)
        if locked.form_type == ApprovalRequest.FormType.LEAVE:
            assertLeaveAllowed(
                locked_user,
                payload["start_date"],
                payload["leave_days"],
                exclude_id=locked.pk,
                leave_category=payload.get("leave_category") or "",
            )
        was_rejected = locked.status == ApprovalRequest.Status.REJECTED
        _applyPayload(locked, payload)
        if was_rejected:
            locked.status = ApprovalRequest.Status.PENDING
            locked.decided_by = None
            locked.decided_at = None
            locked.decision_comment = ""
        locked.save()
        return locked


def decideApproval(approval: ApprovalRequest, actor, decision: str, comment: str) -> ApprovalRequest:
    if approval.status != ApprovalRequest.Status.PENDING:
        raise ApprovalError("APPROVAL_STATUS_INVALID", "只能审批待处理的单据", status=409)
    with transaction.atomic():
        locked = ApprovalRequest.objects.select_for_update().get(pk=approval.pk)
        if locked.status != ApprovalRequest.Status.PENDING:
            raise ApprovalError("APPROVAL_STATUS_INVALID", "只能审批待处理的单据", status=409)
        if decision == "approve" and locked.form_type == ApprovalRequest.FormType.LEAVE:
            applicant = User.objects.select_for_update().get(pk=locked.applicant_id)
            assertLeaveAllowed(
                applicant,
                locked.start_date,
                locked.leave_days,
                exclude_id=locked.pk,
                leave_category=locked.leave_category or "",
            )
        locked.status = (
            ApprovalRequest.Status.APPROVED if decision == "approve" else ApprovalRequest.Status.REJECTED
        )
        locked.decided_by = actor
        locked.decided_at = timezone.now()
        locked.decision_comment = comment or ""
        locked.save(update_fields=["status", "decided_by", "decided_at", "decision_comment", "updated_at"])
        return locked


def withdrawApproval(approval: ApprovalRequest, actor) -> ApprovalRequest:
    if approval.applicant_id != actor.id:
        raise ApprovalError("NOT_FOUND", "单据不存在", status=404)
    if approval.status != ApprovalRequest.Status.PENDING:
        raise ApprovalError("APPROVAL_STATUS_INVALID", "只能撤回待审批的单据", status=409)
    approval.status = ApprovalRequest.Status.WITHDRAWN
    approval.save(update_fields=["status", "updated_at"])
    return approval


def addAttachments(approval: ApprovalRequest, actor, uploads: list) -> ApprovalRequest:
    if approval.applicant_id != actor.id and getattr(actor, "role", "") != "admin":
        raise ApprovalError("NOT_FOUND", "单据不存在", status=404)
    if approval.status not in (ApprovalRequest.Status.PENDING, ApprovalRequest.Status.REJECTED):
        raise ApprovalError("APPROVAL_STATUS_INVALID", "当前状态不可上传附件", status=409)
    if not uploads:
        raise ApprovalError("APPROVAL_ATTACHMENT_REQUIRED", "请选择附件")
    with transaction.atomic():
        locked = ApprovalRequest.objects.select_for_update().get(pk=approval.pk)
        _saveAttachments(locked, uploads, actor)
        return locked


def removeAttachment(approval: ApprovalRequest, attachment: ApprovalAttachment, actor) -> None:
    from apps.common.oss_storage import scheduleStorageDeletesAfterCommit

    if approval.applicant_id != actor.id and getattr(actor, "role", "") != "admin":
        raise ApprovalError("NOT_FOUND", "单据不存在", status=404)
    if approval.status in (ApprovalRequest.Status.APPROVED, ApprovalRequest.Status.WITHDRAWN):
        raise ApprovalError("APPROVAL_STATUS_INVALID", "当前状态不可删除附件", status=409)
    if attachment.request_id != approval.id:
        raise ApprovalError("NOT_FOUND", "附件不存在", status=404)
    if (
        approval.form_type == ApprovalRequest.FormType.EXPENSE
        and approval.status == ApprovalRequest.Status.PENDING
        and approval.attachments.count() <= 1
    ):
        raise ApprovalError("APPROVAL_ATTACHMENT_REQUIRED", "费用单至少保留 1 张票据照片")
    name = attachment.file.name
    attachment.delete()
    scheduleStorageDeletesAfterCommit([name])


def _putText(fields: dict, key: str, value) -> None:
    text = str(value or "").strip()
    if text:
        fields[key] = text


def _putLineItems(fields: dict, items) -> None:
    for index, row in enumerate(items or []):
        if not isinstance(row, dict):
            continue
        _putText(fields, f"content.items.{index}.name", row.get("name"))
        _putText(fields, f"content.items.{index}.remark", row.get("remark"))


def translatableFields(approval: ApprovalRequest) -> dict:
    """只收集员工手写的文字。选项、日期、金额、电话不翻译。"""
    fields: dict[str, str] = {}
    title = str(approval.title or "").strip()
    if title and title != DEFAULT_TITLES.get(approval.form_type):
        fields["title"] = title
    content = approval.content or {}
    form_type = approval.form_type
    if form_type == ApprovalRequest.FormType.LEAVE:
        _putText(fields, "content.reason", content.get("reason"))
        _putText(fields, "content.handover", content.get("handover"))
    elif form_type == ApprovalRequest.FormType.SICK_LEAVE:
        _putText(fields, "content.symptom", content.get("symptom"))
        _putText(fields, "content.hospital", content.get("hospital"))
    elif form_type == ApprovalRequest.FormType.INCIDENT:
        _putText(fields, "content.where", content.get("where"))
        _putText(fields, "content.who", content.get("who"))
        _putText(fields, "content.what", content.get("what"))
        _putText(fields, "content.why", content.get("why"))
        _putText(fields, "content.how", content.get("how"))
    elif form_type == ApprovalRequest.FormType.EXPENSE:
        _putText(fields, "content.payee", content.get("payee"))
        _putText(fields, "content.reason", content.get("reason"))
        _putLineItems(fields, content.get("items"))
    elif form_type == ApprovalRequest.FormType.PROPOSAL:
        _putText(fields, "content.background", content.get("background"))
        _putText(fields, "content.purpose", content.get("purpose"))
        _putText(fields, "content.plan", content.get("plan"))
        _putText(fields, "content.expected_effect", content.get("expected_effect"))
        _putText(fields, "content.risk", content.get("risk"))
        _putLineItems(fields, content.get("items"))
    elif form_type == ApprovalRequest.FormType.SUPPLY_PURCHASE:
        _putText(fields, "content.reason", content.get("reason"))
        _putLineItems(fields, content.get("items"))
    _putText(fields, "decision_comment", approval.decision_comment)
    return fields
