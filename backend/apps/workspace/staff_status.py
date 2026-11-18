"""工作台员工状态墙聚合。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db.models import Sum
from django.utils import timezone

from apps.accounts.models import StaffWorkStatus, User
from apps.approvals.models import ApprovalRequest
from apps.approvals.services import eligibleDate, quotaForYear

UserModel = get_user_model()

INTERNAL_ROLES = (
    User.Role.ADMIN,
    User.Role.PURCHASE,
    User.Role.WAREHOUSE,
    User.Role.PRODUCTION,
)


def displayName(user) -> str:
    name = (getattr(user, "first_name", None) or "").strip()
    return name or user.username


def internalStaffQuerySet():
    return (
        UserModel.objects.filter(is_active=True, role__in=INTERNAL_ROLES)
        .order_by("first_name", "username", "id")
        .select_related("work_status")
    )


def usedLeaveDaysMap(user_ids, year: int) -> dict[int, Decimal]:
    if not user_ids:
        return {}
    rows = (
        ApprovalRequest.objects.filter(
            applicant_id__in=user_ids,
            form_type=ApprovalRequest.FormType.LEAVE,
            status__in=[
                ApprovalRequest.Status.PENDING,
                ApprovalRequest.Status.APPROVED,
            ],
            start_date__year=year,
        )
        .exclude(leave_category=ApprovalRequest.LeaveCategory.REMOTE)
        .values("applicant_id")
        .annotate(total=Sum("leave_days"))
    )
    return {row["applicant_id"]: row["total"] or Decimal("0") for row in rows}


def activeLeaveMap(user_ids, today: date) -> dict[int, ApprovalRequest]:
    if not user_ids:
        return {}
    rows = (
        ApprovalRequest.objects.filter(
            applicant_id__in=user_ids,
            form_type__in=[
                ApprovalRequest.FormType.LEAVE,
                ApprovalRequest.FormType.SICK_LEAVE,
            ],
            status=ApprovalRequest.Status.APPROVED,
            start_date__lte=today,
            end_date__gte=today,
        )
        .order_by("start_date", "id")
    )
    result: dict[int, ApprovalRequest] = {}
    for row in rows:
        if row.applicant_id not in result:
            result[row.applicant_id] = row
    return result


def buildStaffStatusList(*, today: date | None = None) -> list[dict]:
    today = today or timezone.localdate()
    year = today.year
    users = list(internalStaffQuerySet())
    user_ids = [u.id for u in users]
    used_map = usedLeaveDaysMap(user_ids, year)
    leave_map = activeLeaveMap(user_ids, today)

    items = []
    for user in users:
        leave = leave_map.get(user.id)
        work = getattr(user, "work_status", None)
        work_status = work.status if work else StaffWorkStatus.Status.ON_SITE
        work_note = work.note if work else ""
        used = used_map.get(user.id) or Decimal("0")
        total = quotaForYear(user.hire_date, year)
        remaining = total - used
        if remaining < 0:
            remaining = Decimal("0")
        one = Decimal("0.1")
        eligible = eligibleDate(user.hire_date)
        item = {
            "user_id": user.id,
            "display_name": displayName(user),
            "work_status": work_status,
            "work_note": work_note,
            "on_leave": leave is not None,
            "leave": None,
            "used_leave_days": str(used.quantize(one)),
            "leave_total": str(total.quantize(one)),
            "leave_remaining": str(remaining.quantize(one)),
            "leave_eligible": bool(eligible and eligible <= today),
        }
        if leave is not None:
            item["leave"] = {
                "form_type": leave.form_type,
                "start_date": leave.start_date.isoformat() if leave.start_date else None,
                "end_date": leave.end_date.isoformat() if leave.end_date else None,
                "leave_days_span": str(leave.leave_days) if leave.leave_days is not None else None,
            }
        items.append(item)

    items.sort(key=lambda row: (0 if row["on_leave"] else 1, row["display_name"].lower(), row["user_id"]))
    return items
