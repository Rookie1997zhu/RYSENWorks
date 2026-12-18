import os

from django.db import transaction
from django.http import FileResponse
from rest_framework.parsers import FormParser, MultiPartParser

from apps.audit.models import AuditLog
from apps.audit.services import snapshot
from apps.common.oss_storage import scheduleStorageDeletesAfterCommit
from apps.common.response import fail, ok

from .audit import recordAccountingAudit
from .ledger import ledgerOrders
from .models import AccountingAttachment, Expense, MonthlyPay, MonthlySales, Payment, Payout
from .serializers import (
    AttachmentOwnerSerializer,
    AttachmentSerializer,
    ExpenseQuerySerializer,
    ExpenseSerializer,
    SalesSerializer,
    SummaryQuerySerializer,
    invalid,
)
from .summary import monthReference, yearSummary
from .views_base import AccountingView, RecordDetailView, createRecord, notFound

SALES_FIELDS = ("sales_amount", "sales_cost", "note")
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".pdf", ".xlsx", ".xls", ".csv", ".docx", ".doc"}
MAX_ATTACHMENT_BYTES = 20 * 1024 * 1024
OWNER_QUERYSETS = {
    "order": ledgerOrders,
    "payment": Payment.objects.all,
    "sales": MonthlySales.objects.all,
    "expense": Expense.objects.all,
    "pay": MonthlyPay.objects.all,
    "payout": Payout.objects.all,
}


def validPeriod(year, month):
    return 2000 <= year <= 2100 and 1 <= month <= 12


class SalesView(AccountingView):
    def get(self, request, year, month):
        if not validPeriod(year, month):
            return notFound(request)
        record = MonthlySales.objects.filter(year=year, month=month).first()
        return ok(
            {
                "record": SalesSerializer(record).data if record else None,
                "reference": monthReference(year, month),
            },
            request=request,
        )

    def put(self, request, year, month):
        if not validPeriod(year, month):
            return notFound(request)
        existing = MonthlySales.objects.filter(year=year, month=month).first()
        serializer = SalesSerializer(existing, data=request.data)
        if not serializer.is_valid():
            return invalid(serializer, request)
        with transaction.atomic():
            before = snapshot(existing, SALES_FIELDS) if existing else {}
            record = serializer.save(year=year, month=month)
            recordAccountingAudit(
                request, "sales", record, before, snapshot(record, SALES_FIELDS),
                action=AuditLog.Action.UPDATE if existing else AuditLog.Action.CREATE,
            )
        return ok(SalesSerializer(record).data, message="已保存", request=request)


class ExpenseListView(AccountingView):
    def get(self, request):
        query = ExpenseQuerySerializer(data=request.query_params)
        if not query.is_valid():
            return invalid(query, request)
        data = query.validated_data
        qs = Expense.objects.filter(year=data["year"])
        if data.get("month"):
            qs = qs.filter(month=data["month"])
        if data.get("category"):
            qs = qs.filter(category=data["category"])
        return ok({"items": ExpenseSerializer(qs, many=True).data}, request=request)

    def post(self, request):
        return createRecord(request, ExpenseSerializer, "expense")


class ExpenseDetailView(RecordDetailView):
    serializerClass = ExpenseSerializer
    kind = "expense"


class AttachmentListView(AccountingView):
    parser_classes = [MultiPartParser, FormParser]

    def get(self, request):
        owner = AttachmentOwnerSerializer(data=request.query_params)
        if not owner.is_valid():
            return invalid(owner, request)
        qs = AccountingAttachment.objects.filter(**owner.validated_data)
        return ok({"items": AttachmentSerializer(qs, many=True).data}, request=request)

    def post(self, request):
        owner = AttachmentOwnerSerializer(data=request.data)
        if not owner.is_valid():
            return invalid(owner, request)
        data = owner.validated_data
        if not OWNER_QUERYSETS[data["owner_type"]]().filter(pk=data["owner_id"]).exists():
            return notFound(request)
        upload = request.FILES.get("file")
        if not upload:
            return fail("VALIDATION_ERROR", "请上传文件", request=request)
        if os.path.splitext(upload.name)[1].lower() not in ALLOWED_EXTENSIONS:
            return fail("VALIDATION_ERROR", "不支持的文件类型", request=request)
        if upload.size > MAX_ATTACHMENT_BYTES:
            return fail("VALIDATION_ERROR", "单个文件不能超过 20 MB", request=request)
        with transaction.atomic():
            row = AccountingAttachment.objects.create(
                file=upload,
                original_name=os.path.basename(upload.name)[-255:],
                size=upload.size,
                uploaded_by=request.user,
                **data,
            )
            recordAccountingAudit(
                request, "attachment", row, {}, {"file": row.original_name, "owner": f"{row.owner_type}#{row.owner_id}"},
                action=AuditLog.Action.CREATE,
            )
        return ok(AttachmentSerializer(row).data, message="已上传", request=request, status=201)


class AttachmentDetailView(AccountingView):
    def delete(self, request, pk):
        row = AccountingAttachment.objects.filter(pk=pk).first()
        if row is None:
            return notFound(request)
        with transaction.atomic():
            recordAccountingAudit(
                request, "attachment", row, {"file": row.original_name}, {}, action=AuditLog.Action.DELETE
            )
            name = row.file.name
            row.delete()
            scheduleStorageDeletesAfterCommit([name])
        return ok({}, message="已删除", request=request)


class AttachmentDownloadView(AccountingView):
    def get(self, request, pk):
        row = AccountingAttachment.objects.filter(pk=pk).first()
        if row is None:
            return notFound(request)
        return FileResponse(row.file.open("rb"), as_attachment=True, filename=row.original_name)


class SummaryView(AccountingView):
    def get(self, request):
        query = SummaryQuerySerializer(data=request.query_params)
        if not query.is_valid():
            return invalid(query, request)
        return ok(yearSummary(query.validated_data["year"]), request=request)
