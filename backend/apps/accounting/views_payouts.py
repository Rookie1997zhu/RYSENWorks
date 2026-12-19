from django.db import transaction

from apps.audit.models import AuditLog
from apps.audit.services import snapshot
from apps.common.response import fail, ok

from .audit import recordAccountingAudit
from .models import Payout
from .serializers import PayoutSerializer, invalid
from .views_base import AccountingView, RecordDetailView

PAYOUT_FIELDS = [f for f in PayoutSerializer.Meta.fields if f != "id"]


class PayoutListView(AccountingView):
    def get(self, request):
        params = request.query_params
        try:
            if params.get("expense"):
                qs = Payout.objects.filter(expense_id=int(params["expense"]))
            elif params.get("wage_year") and params.get("wage_month"):
                qs = Payout.objects.filter(wage_year=int(params["wage_year"]), wage_month=int(params["wage_month"]))
            else:
                qs = None
        except ValueError:
            qs = None
        if qs is None:
            return fail("VALIDATION_ERROR", "请指定费用，或工资的年和月", request=request)
        return ok({"items": PayoutSerializer(qs, many=True).data}, request=request)

    def post(self, request):
        serializer = PayoutSerializer(data=request.data)
        if not serializer.is_valid():
            return invalid(serializer, request)
        with transaction.atomic():
            payout = serializer.save(created_by=request.user)
            recordAccountingAudit(
                request, "payout", payout, {}, snapshot(payout, PAYOUT_FIELDS), action=AuditLog.Action.CREATE
            )
        return ok(PayoutSerializer(payout).data, message="已添加", request=request, status=201)


class PayoutDetailView(RecordDetailView):
    serializerClass = PayoutSerializer
    kind = "payout"
