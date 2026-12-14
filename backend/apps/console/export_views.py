"""Admin spreadsheet exports. Streams an xlsx and records one audit row per download."""

from datetime import datetime, time, timedelta
from io import BytesIO

from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from rest_framework.throttling import ScopedRateThrottle

from apps.accounts.models import LoginLog
from apps.approvals.models import ApprovalRequest
from apps.audit.models import AuditLog
from apps.audit.services import recordAudit
from apps.common.response import fail
from apps.console.views import ConsoleAdminView

MAX_EXPORT_ROWS = 50000
MAX_RANGE_DAYS = 366

KINDS = ("audit-logs", "login-logs", "approvals")

HEADERS = {
    "audit-logs": {
        "zh-CN": ["时间", "操作人", "动作", "对象类型", "对象", "订单号", "变更", "IP"],
        "ko-KR": ["시간", "작업자", "동작", "대상 유형", "대상", "주문번호", "변경", "IP"],
    },
    "login-logs": {
        "zh-CN": ["时间", "账号", "方式", "结果", "原因", "IP", "终端"],
        "ko-KR": ["시간", "계정", "방식", "결과", "사유", "IP", "단말"],
    },
    "approvals": {
        "zh-CN": ["单号", "类型", "申请人", "状态", "起始日期", "结束日期", "天数", "金额", "审批人", "审批时间", "审批意见"],
        "ko-KR": ["문서번호", "유형", "신청자", "상태", "시작일", "종료일", "일수", "금액", "결재자", "결재 시간", "결재 의견"],
    },
}

AUDIT_ACTIONS = {
    "zh-CN": dict(AuditLog.Action.choices),
    "ko-KR": {
        "create": "생성",
        "update": "수정",
        "delete": "삭제",
        "reset_password": "비밀번호 재설정",
        "force_logout": "강제 로그아웃",
    },
}

LOGIN_METHODS = {
    "zh-CN": dict(LoginLog.Method.choices),
    "ko-KR": {"password": "계정 비밀번호", "wechat": "위챗 로그인", "wechat_bind": "위챗 연결"},
}

LOGIN_RESULT = {"zh-CN": {True: "成功", False: "失败"}, "ko-KR": {True: "성공", False: "실패"}}

APPROVAL_TYPES = {
    "zh-CN": dict(ApprovalRequest.FormType.choices),
    "ko-KR": {
        "leave": "휴가신청서",
        "sick_leave": "병가신청서",
        "incident": "경위서",
        "expense": "지출결의서",
        "proposal": "품의서",
    },
}

APPROVAL_STATUS = {
    "zh-CN": dict(ApprovalRequest.Status.choices),
    "ko-KR": {"pending": "결재 대기", "approved": "승인", "rejected": "반려", "withdrawn": "철회"},
}


def _parse_date(raw: str):
    try:
        return datetime.strptime(raw, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def _window(start_date, end_date):
    start = timezone.make_aware(datetime.combine(start_date, time.min))
    end = timezone.make_aware(datetime.combine(end_date + timedelta(days=1), time.min))
    return start, end


def _display(user) -> str:
    if user is None:
        return ""
    name = (getattr(user, "first_name", "") or "").strip()
    return name or user.username


def _audit_queryset(params, start, end):
    qs = AuditLog.objects.select_related("order").filter(created_at__gte=start, created_at__lt=end)
    if params.get("target_type"):
        qs = qs.filter(target_type=params["target_type"])
    if params.get("action"):
        qs = qs.filter(action=params["action"])
    if params.get("actor"):
        qs = qs.filter(actor_id=params["actor"])
    if params.get("order"):
        qs = qs.filter(order_id=params["order"])
    keyword = (params.get("search") or "").strip()
    if keyword:
        qs = qs.filter(
            Q(target_label__icontains=keyword)
            | Q(actor_name__icontains=keyword)
            | Q(order__order_no__icontains=keyword)
        )
    return qs.order_by("created_at", "id")


def _login_queryset(params, start, end):
    qs = LoginLog.objects.filter(created_at__gte=start, created_at__lt=end)
    success = params.get("success")
    if success in ("true", "false"):
        qs = qs.filter(success=success == "true")
    if params.get("method"):
        qs = qs.filter(method=params["method"])
    if params.get("user"):
        qs = qs.filter(user_id=params["user"])
    keyword = (params.get("search") or "").strip()
    if keyword:
        qs = qs.filter(Q(username__icontains=keyword) | Q(ip__startswith=keyword))
    return qs.order_by("created_at", "id")


def _approval_queryset(params, start, end):
    qs = ApprovalRequest.objects.select_related("applicant", "decided_by").filter(
        created_at__gte=start, created_at__lt=end
    )
    if params.get("form_type"):
        qs = qs.filter(form_type=params["form_type"])
    if params.get("status"):
        qs = qs.filter(status=params["status"])
    keyword = (params.get("search") or "").strip()
    if keyword:
        qs = qs.filter(Q(doc_no__icontains=keyword) | Q(title__icontains=keyword))
    return qs.order_by("created_at", "id")


def _changes_text(changes) -> str:
    if not changes:
        return ""
    parts = []
    for field, pair in changes.items():
        if isinstance(pair, (list, tuple)) and len(pair) == 2:
            parts.append(f"{field}: {pair[0]} -> {pair[1]}")
        else:
            parts.append(f"{field}: {pair}")
    return "; ".join(parts)


def _rows(kind, lang, queryset):
    if kind == "audit-logs":
        actions = AUDIT_ACTIONS[lang]
        for row in queryset.iterator(chunk_size=500):
            yield [
                timezone.localtime(row.created_at).strftime("%Y-%m-%d %H:%M:%S"),
                row.actor_name,
                actions.get(row.action, row.action),
                row.target_type,
                row.target_label,
                row.order.order_no if row.order_id else "",
                # 会计记录的金额不进 Excel 导出
                "" if row.target_type.startswith("accounting") else _changes_text(row.changes),
                row.ip or "",
            ]
        return
    if kind == "login-logs":
        methods = LOGIN_METHODS[lang]
        results = LOGIN_RESULT[lang]
        for row in queryset.iterator(chunk_size=500):
            yield [
                timezone.localtime(row.created_at).strftime("%Y-%m-%d %H:%M:%S"),
                row.username,
                methods.get(row.method, row.method),
                results[bool(row.success)],
                row.reason,
                row.ip or "",
                row.client,
            ]
        return
    types = APPROVAL_TYPES[lang]
    statuses = APPROVAL_STATUS[lang]
    for row in queryset.iterator(chunk_size=500):
        yield [
            row.doc_no,
            types.get(row.form_type, row.form_type),
            _display(row.applicant),
            statuses.get(row.status, row.status),
            row.start_date.isoformat() if row.start_date else "",
            row.end_date.isoformat() if row.end_date else "",
            "" if row.leave_days is None else str(row.leave_days),
            "" if row.amount is None else str(row.amount),
            _display(row.decided_by),
            timezone.localtime(row.decided_at).strftime("%Y-%m-%d %H:%M:%S") if row.decided_at else "",
            row.decision_comment,
        ]


def _workbook(kind, lang, queryset) -> bytes:
    book = Workbook(write_only=True)
    sheet = book.create_sheet("export")
    sheet.append(HEADERS[kind][lang])
    for row in _rows(kind, lang, queryset):
        sheet.append(row)
    buffer = BytesIO()
    book.save(buffer)
    return buffer.getvalue()


class ConsoleExportView(ConsoleAdminView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "export"

    def get(self, request, kind):
        if kind not in KINDS:
            return fail("NOT_FOUND", "未知导出类型", request=request, status=404)
        params = request.query_params
        start_date = _parse_date(params.get("start_date") or "")
        end_date = _parse_date(params.get("end_date") or "")
        if start_date is None or end_date is None or end_date < start_date:
            return fail("EXPORT_RANGE_INVALID", "请选择有效的日期区间", request=request, status=400)
        if (end_date - start_date).days > MAX_RANGE_DAYS - 1:
            return fail("EXPORT_RANGE_INVALID", "日期区间不能超过 366 天", request=request, status=400)
        lang = params.get("lang") or "zh-CN"
        if lang not in ("zh-CN", "ko-KR"):
            return fail("EXPORT_RANGE_INVALID", "lang 只能是 zh-CN 或 ko-KR", request=request, status=400)
        start, end = _window(start_date, end_date)
        raw = {key: params.get(key) or "" for key in ("target_type", "action", "actor", "order", "search", "success", "method", "user", "form_type", "status")}
        builders = {
            "audit-logs": _audit_queryset,
            "login-logs": _login_queryset,
            "approvals": _approval_queryset,
        }
        queryset = builders[kind](raw, start, end)
        count = queryset.count()
        if count > MAX_EXPORT_ROWS:
            return fail(
                "EXPORT_TOO_MANY_ROWS",
                "导出行数超过 50000，请缩小日期区间",
                request=request,
                status=400,
            )
        content = _workbook(kind, lang, queryset)
        recordAudit(
            request,
            target_type="export",
            target_id=kind,
            action=AuditLog.Action.CREATE,
            target_label=kind,
            changes={
                "kind": [None, kind],
                "start_date": [None, start_date.isoformat()],
                "end_date": [None, end_date.isoformat()],
                "rows": [None, count],
            },
        )
        response = HttpResponse(
            content,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = f'attachment; filename="{kind}.xlsx"'
        return response
