from decimal import Decimal

from django.db import transaction
from django.db.models import Q

from apps.audit.models import AuditLog
from apps.audit.services import snapshot
from apps.common.response import fail, ok

from .amounts import money
from .audit import recordAccountingAudit
from .ledger import ZERO
from .models import Attendance, Employee, MonthlyPay
from .payouts import wageDue, wagePaid
from .serializers import WAGE_BELOW_PAID, AttendanceSerializer, EmployeeSerializer, PaySerializer, invalid
from .views_base import AccountingView, RecordDetailView, createRecord, notFound
from .views_costs import validPeriod

PAY_FIELDS = ("amount", "group")


def attendanceHours(clock_in, clock_out, break_minutes, status) -> Decimal:
    if status in ("leave", "absent") or clock_in is None or clock_out is None:
        return Decimal("0.0")
    start = clock_in.hour * 60 + clock_in.minute
    end = clock_out.hour * 60 + clock_out.minute
    if end <= start:
        end += 24 * 60
    minutes = max(end - start - (break_minutes or 0), 0)
    return (Decimal(minutes) / 60).quantize(Decimal("0.1"))


def _record(item):
    data = AttendanceSerializer(item).data
    data["hours"] = f"{attendanceHours(item.clock_in, item.clock_out, item.break_minutes, item.status)}"
    return data


class PayrollMonthView(AccountingView):
    def get(self, request, year, month):
        if not validPeriod(year, month):
            return notFound(request)
        pays = {p.employee_id: p for p in MonthlyPay.objects.filter(year=year, month=month)}
        records = {}
        for item in Attendance.objects.filter(work_date__year=year, work_date__month=month):
            records.setdefault(item.employee_id, []).append(item)
        employees = []
        totals = {"management": ZERO, "production": ZERO}
        for employee in Employee.objects.filter(Q(active=True) | Q(pk__in=set(pays) | set(records))):
            pay = pays.get(employee.id)
            rows = [_record(item) for item in records.get(employee.id, [])]
            # 已发过工资的月份按当时的类别归组
            group = pay.group if pay else employee.group
            if pay:
                totals[pay.group] += pay.amount
            employees.append(
                {
                    "id": employee.id,
                    "name": employee.name,
                    "group": group,
                    "current_group": employee.group,
                    "active": employee.active,
                    "pay": {"id": pay.id, "amount": money(pay.amount)} if pay else None,
                    "records": rows,
                    "days": sum(1 for r in rows if Decimal(r["hours"]) > 0),
                    "hours": f"{sum((Decimal(r['hours']) for r in rows), Decimal('0.0'))}",
                }
            )
        labor = totals["management"] + totals["production"]
        paid = wagePaid(year, month)
        return ok(
            {
                "employees": employees,
                "totals": {
                    "management": money(totals["management"]),
                    "production": money(totals["production"]),
                    "labor": money(labor),
                    "paid": money(paid),
                    "unpaid": money(labor - paid),
                },
            },
            request=request,
        )


class PayView(AccountingView):
    def put(self, request, year, month, employee_id):
        employee = Employee.objects.filter(pk=employee_id).first()
        if employee is None or not validPeriod(year, month):
            return notFound(request)
        serializer = PaySerializer(data=request.data)
        if not serializer.is_valid():
            return invalid(serializer, request)
        with transaction.atomic():
            pay = MonthlyPay.objects.filter(employee=employee, year=year, month=month).first()
            created = pay is None
            before = {} if created else snapshot(pay, PAY_FIELDS)
            oldAmount = Decimal("0") if created else pay.amount
            newDue = wageDue(year, month) - oldAmount + serializer.validated_data["amount"]
            if newDue < wagePaid(year, month):
                return fail(WAGE_BELOW_PAID, "本月应发不能小于已发放金额", request=request)
            if created:
                pay = MonthlyPay(employee=employee, year=year, month=month, group=employee.group)
            pay.amount = serializer.validated_data["amount"]
            pay.save()
            recordAccountingAudit(
                request, "pay", pay, before, snapshot(pay, PAY_FIELDS),
                action=AuditLog.Action.CREATE if created else AuditLog.Action.UPDATE,
            )
        return ok({"id": pay.id, "amount": money(pay.amount)}, message="已保存", request=request)


class EmployeeListView(AccountingView):
    def post(self, request):
        return createRecord(request, EmployeeSerializer, "employee")


class EmployeeDetailView(RecordDetailView):
    serializerClass = EmployeeSerializer
    kind = "employee"

    def delete(self, request, pk):
        employee = Employee.objects.filter(pk=pk).first()
        if employee and (employee.pays.exists() or employee.attendance.exists()):
            before = snapshot(employee, ("active",))
            employee.active = False
            employee.save(update_fields=["active"])
            recordAccountingAudit(
                request, "employee", employee, before, snapshot(employee, ("active",)),
                action=AuditLog.Action.UPDATE,
            )
            return ok({"deactivated": True}, message="已停用", request=request)
        return super().delete(request, pk)


class AttendanceListView(AccountingView):
    def post(self, request):
        return createRecord(request, AttendanceSerializer, "attendance")


class AttendanceDetailView(RecordDetailView):
    serializerClass = AttendanceSerializer
    kind = "attendance"
