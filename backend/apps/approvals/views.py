import json
import os

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.approvals.models import ApprovalRequest
from apps.approvals.serializers import (
    ApprovalCalendarQuerySerializer,
    ApprovalSerializer,
    ApprovalWriteSerializer,
    DecisionSerializer,
)
from apps.approvals.services import (
    ApprovalError,
    addAttachments,
    canDecideApproval,
    createApproval,
    decideApproval,
    leaveBalance,
    removeAttachment,
    translatableFields,
    updateApproval,
    withdrawApproval,
)
from apps.common.gemini_translate import (
    GeminiNotConfiguredError,
    GeminiRateLimitError,
    GeminiTranslateError,
    translate_fields,
)
from apps.audit.models import AuditLog
from apps.audit.services import recordAudit
from apps.common.pagination import StandardPagination
from apps.common.permissions import IsNotCustomerRole
from apps.common.response import fail, ok

ORDERING_FIELDS = {
    "created_at": "created_at",
    "-created_at": "-created_at",
    "amount": "amount",
    "-amount": "-amount",
    "start_date": "start_date",
    "-start_date": "-start_date",
    "doc_no": "doc_no",
    "-doc_no": "-doc_no",
}


def _error(exc: ApprovalError, request):
    return fail(exc.code, exc.message, errors=exc.errors, request=request, status=exc.status)


def _payloadAndFiles(request):
    content_type = request.content_type or ""
    if "multipart/form-data" in content_type:
        raw = request.data.get("data") or "{}"
        if not isinstance(raw, str):
            raw = str(raw)
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            return None, None, fail("VALIDATION_ERROR", "data 不是合法 JSON", request=request, status=400)
        return payload, request.FILES.getlist("files"), None
    return request.data, [], None


def _reload(approval):
    obj = (
        ApprovalRequest.objects.select_related("applicant", "decided_by")
        .prefetch_related("attachments")
        .get(pk=approval.pk)
    )
    obj.attachment_count = len(obj.attachments.all())
    return obj


def _visible(request, pk):
    qs = ApprovalRequest.objects.select_related("applicant", "decided_by").prefetch_related("attachments")
    role = request.user.role
    if role == "admin":
        pass
    elif role == "purchase":
        qs = qs.filter(
            Q(applicant=request.user)
            | Q(form_type=ApprovalRequest.FormType.SUPPLY_PURCHASE)
        )
    else:
        qs = qs.filter(applicant=request.user)
    approval = qs.filter(pk=pk).first()
    if approval is None:
        return None
    return approval


class ApprovalCollectionView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def get(self, request):
        scope = (request.query_params.get("scope") or "mine").strip()
        if scope not in ("mine", "todo", "all"):
            return fail("VALIDATION_ERROR", "scope 无效", request=request, status=400)
        role = request.user.role
        if scope in ("todo", "all") and role not in ("admin", "purchase"):
            return fail("AUTH_FORBIDDEN", "无权限查看", request=request, status=403)
        qs = ApprovalRequest.objects.select_related("applicant", "decided_by").annotate(
            attachment_count=Count("attachments")
        )
        if scope == "mine":
            qs = qs.filter(applicant=request.user)
        elif scope == "todo":
            qs = qs.filter(status=ApprovalRequest.Status.PENDING)
        if role == "purchase" and scope in ("todo", "all"):
            qs = qs.filter(form_type=ApprovalRequest.FormType.SUPPLY_PURCHASE)
        form_type = (request.query_params.get("form_type") or "").strip()
        if form_type:
            if form_type not in ApprovalRequest.FormType.values:
                return fail("VALIDATION_ERROR", "form_type 无效", request=request, status=400)
            if role == "purchase" and scope in ("todo", "all") and form_type != ApprovalRequest.FormType.SUPPLY_PURCHASE:
                return fail("AUTH_FORBIDDEN", "采购仅可查看内部采购", request=request, status=403)
            qs = qs.filter(form_type=form_type)
        status_value = (request.query_params.get("status") or "").strip()
        if status_value:
            if status_value not in ApprovalRequest.Status.values:
                return fail("VALIDATION_ERROR", "status 无效", request=request, status=400)
            qs = qs.filter(status=status_value)
        search = (request.query_params.get("search") or "").strip()
        if search:
            qs = qs.filter(Q(doc_no__icontains=search) | Q(title__icontains=search))
        ordering = ORDERING_FIELDS.get(request.query_params.get("ordering") or "-created_at", "-created_at")
        qs = qs.order_by(ordering, "-id")
        paginator = StandardPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        data = ApprovalSerializer(page, many=True).data
        return paginator.get_paginated_response(data)

    def post(self, request):
        payload, uploads, error = _payloadAndFiles(request)
        if error is not None:
            return error
        serializer = ApprovalWriteSerializer(data=payload)
        serializer.is_valid(raise_exception=True)
        try:
            approval = createApproval(request.user, serializer.validated_data, uploads)
        except ApprovalError as exc:
            return _error(exc, request)
        recordAudit(
            request,
            target_type="approval",
            target_id=approval.pk,
            action=AuditLog.Action.CREATE,
            target_label=approval.doc_no,
            changes={"status": ["", approval.status], "form_type": ["", approval.form_type]},
        )
        return ok(ApprovalSerializer(_reload(approval)).data, message="已提交", request=request, status=201)


class ApprovalDetailView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def get(self, request, pk):
        approval = _visible(request, pk)
        if approval is None:
            return fail("NOT_FOUND", "单据不存在", request=request, status=404)
        approval.attachment_count = approval.attachments.count()
        return ok(ApprovalSerializer(approval).data, request=request)

    def patch(self, request, pk):
        approval = ApprovalRequest.objects.filter(pk=pk, applicant=request.user).first()
        if approval is None:
            return fail("NOT_FOUND", "单据不存在", request=request, status=404)
        payload, _uploads, error = _payloadAndFiles(request)
        if error is not None:
            return error
        if isinstance(payload, dict):
            payload = {**payload, "form_type": approval.form_type}
        serializer = ApprovalWriteSerializer(data=payload)
        serializer.is_valid(raise_exception=True)
        before = approval.status
        try:
            updated = updateApproval(approval, request.user, serializer.validated_data)
        except ApprovalError as exc:
            return _error(exc, request)
        recordAudit(
            request,
            target_type="approval",
            target_id=updated.pk,
            action=AuditLog.Action.UPDATE,
            target_label=updated.doc_no,
            changes={"status": [before, updated.status]},
        )
        return ok(ApprovalSerializer(_reload(updated)).data, message="已保存", request=request)


class ApprovalDecisionView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def post(self, request, pk):
        approval = get_object_or_404(ApprovalRequest, pk=pk)
        if not canDecideApproval(request.user, approval):
            return fail("AUTH_FORBIDDEN", "无权限审批", request=request, status=403)
        serializer = DecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        before = approval.status
        try:
            updated = decideApproval(
                approval,
                request.user,
                serializer.validated_data["decision"],
                serializer.validated_data["comment"],
            )
        except ApprovalError as exc:
            return _error(exc, request)
        recordAudit(
            request,
            target_type="approval",
            target_id=updated.pk,
            action=AuditLog.Action.UPDATE,
            target_label=updated.doc_no,
            changes={"status": [before, updated.status], "comment": ["", updated.decision_comment]},
        )
        return ok(ApprovalSerializer(_reload(updated)).data, message="已审批", request=request)


class ApprovalWithdrawalView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def post(self, request, pk):
        approval = ApprovalRequest.objects.filter(pk=pk).first()
        if approval is None or approval.applicant_id != request.user.id:
            return fail("NOT_FOUND", "单据不存在", request=request, status=404)
        before = approval.status
        try:
            updated = withdrawApproval(approval, request.user)
        except ApprovalError as exc:
            return _error(exc, request)
        recordAudit(
            request,
            target_type="approval",
            target_id=updated.pk,
            action=AuditLog.Action.UPDATE,
            target_label=updated.doc_no,
            changes={"status": [before, updated.status]},
        )
        return ok(ApprovalSerializer(_reload(updated)).data, message="已撤回", request=request)


class ApprovalAttachmentView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def post(self, request, pk):
        approval = ApprovalRequest.objects.filter(pk=pk).first()
        if approval is None:
            return fail("NOT_FOUND", "单据不存在", request=request, status=404)
        if request.user.role != "admin" and approval.applicant_id != request.user.id:
            return fail("NOT_FOUND", "单据不存在", request=request, status=404)
        uploads = request.FILES.getlist("files") or request.FILES.getlist("file")
        try:
            updated = addAttachments(approval, request.user, uploads)
        except ApprovalError as exc:
            return _error(exc, request)
        names = [os.path.basename(getattr(item, "name", "") or "") for item in uploads]
        recordAudit(
            request,
            target_type="approval",
            target_id=updated.pk,
            action=AuditLog.Action.CREATE,
            target_label=updated.doc_no,
            changes={"attachments": [None, names]},
        )
        return ok(ApprovalSerializer(_reload(updated)).data, message="已上传", request=request, status=201)


class ApprovalAttachmentDetailView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def delete(self, request, pk, aid):
        approval = ApprovalRequest.objects.filter(pk=pk).first()
        if approval is None:
            return fail("NOT_FOUND", "单据不存在", request=request, status=404)
        attachment = approval.attachments.filter(pk=aid).first()
        if attachment is None:
            return fail("NOT_FOUND", "附件不存在", request=request, status=404)
        name = attachment.original_name or os.path.basename(attachment.file.name or "")
        try:
            removeAttachment(approval, attachment, request.user)
        except ApprovalError as exc:
            return _error(exc, request)
        recordAudit(
            request,
            target_type="approval",
            target_id=approval.pk,
            action=AuditLog.Action.DELETE,
            target_label=approval.doc_no,
            changes={"attachment": [name, None]},
        )
        return ok({}, message="已删除", request=request)


class ApprovalTranslationView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def post(self, request, pk):
        approval = _visible(request, pk)
        if approval is None:
            return fail("NOT_FOUND", "单据不存在", request=request, status=404)
        target_lang = (request.data.get("target_lang") or "").strip()
        if target_lang not in ("zh-CN", "ko-KR"):
            return fail("VALIDATION_ERROR", "无效目标语言", request=request, status=400)
        fields = translatableFields(approval)
        if not fields:
            return ok({"target_lang": target_lang, "fields": {}}, request=request)
        try:
            translated = translate_fields(fields, target_lang, user_id=request.user.id)
        except GeminiNotConfiguredError:
            return fail("GEMINI_NOT_CONFIGURED", "翻译服务未配置", request=request, status=503)
        except GeminiRateLimitError:
            return fail("GEMINI_RATE_LIMITED", "翻译请求过于频繁，请稍后再试", request=request, status=429)
        except GeminiTranslateError:
            return fail("GEMINI_TRANSLATE_FAILED", "翻译失败，请稍后重试", request=request, status=502)
        return ok({"target_lang": target_lang, "fields": translated}, message="翻译成功", request=request)


class LeaveBalanceView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def get(self, request):
        user = request.user
        user_id = (request.query_params.get("user") or "").strip()
        if user_id:
            if request.user.role != "admin":
                return fail("AUTH_FORBIDDEN", "仅管理员可查询他人额度", request=request, status=403)
            from django.contrib.auth import get_user_model

            target = get_user_model().objects.filter(pk=user_id).first()
            if target is None:
                return fail("NOT_FOUND", "用户不存在", request=request, status=404)
            user = target
        year_raw = (request.query_params.get("year") or "").strip()
        year = None
        if year_raw:
            try:
                year = int(year_raw)
            except ValueError:
                return fail("VALIDATION_ERROR", "year 无效", request=request, status=400)
        balance = leaveBalance(user, year)
        return ok(
            {
                "year": balance["year"],
                "hire_date": balance["hire_date"].isoformat() if balance["hire_date"] else None,
                "eligible_date": balance["eligible_date"].isoformat() if balance["eligible_date"] else None,
                "total": str(balance["total"]),
                "used": str(balance["used"]),
                "remaining": str(balance["remaining"]),
            },
            request=request,
        )


def _applicantName(user):
    name = (getattr(user, "first_name", None) or "").strip()
    return name or user.username


class ApprovalCalendarView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def get(self, request):
        query = ApprovalCalendarQuerySerializer(
            data={
                "from_date": request.query_params.get("from"),
                "to_date": request.query_params.get("to"),
            }
        )
        if not query.is_valid():
            return fail(
                "VALIDATION_ERROR",
                "校验失败",
                errors=query.errors,
                request=request,
                status=400,
            )
        from_date = query.validated_data["from_date"]
        to_date = query.validated_data["to_date"]
        rows = (
            ApprovalRequest.objects.select_related("applicant")
            .filter(
                form_type__in=(ApprovalRequest.FormType.LEAVE, ApprovalRequest.FormType.SICK_LEAVE),
                status__in=(ApprovalRequest.Status.PENDING, ApprovalRequest.Status.APPROVED),
                start_date__lte=to_date,
                end_date__gte=from_date,
            )
            .order_by("start_date", "id")
        )
        data = [
            {
                "id": row.id,
                "form_type": row.form_type,
                "status": row.status,
                "applicant_name": _applicantName(row.applicant),
                "start_date": row.start_date.isoformat() if row.start_date else None,
                "end_date": row.end_date.isoformat() if row.end_date else None,
                "start_half": row.start_half,
                "end_half": row.end_half,
            }
            for row in rows
        ]
        return ok(data, request=request)


class ApprovalSummaryView(APIView):
    permission_classes = [IsAuthenticated, IsNotCustomerRole]

    def get(self, request):
        role = request.user.role
        if role not in ("admin", "purchase"):
            return fail("AUTH_FORBIDDEN", "无权限", request=request, status=403)
        qs = ApprovalRequest.objects.filter(status=ApprovalRequest.Status.PENDING)
        if role == "purchase":
            qs = qs.filter(form_type=ApprovalRequest.FormType.SUPPLY_PURCHASE)
        return ok({"todo_count": qs.count()}, request=request)
