from django.db import transaction
from django.db.models import Count
from django.http import HttpResponse
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.audit.services import snapshot
from apps.common.response import ok
from apps.orders.cover_thumb import syncOrderCoverThumb
from apps.orders.rich_media_urls import extractRichFilesObjectName, prefetchCoverImageExistence, resignMediaSrc

from .audit import recordAccountingAudit
from .export import buildLedgerWorkbook
from .ledger import buildLedger, ledgerOrders
from .models import AccountingAttachment, OrderLedger, Payment
from .serializers import (
    LedgerExportSerializer,
    LedgerQuerySerializer,
    LedgerUpdateSerializer,
    PaymentSerializer,
    SettleSerializer,
    invalid,
)
from .views_base import AccountingView, RecordDetailView, notFound

LEDGER_FIELDS = ("amount_override", "cost_override", "shipped_on", "note", "settled")


def _coverThumb(order):
    """订单的缩略图路径：没有就现生成一次；生成不了（外链等）返回空。"""
    thumb = (order.cover_thumb or "").strip()
    if not thumb and (order.image_html or "").strip():
        thumb = syncOrderCoverThumb(order)
    return thumb


def thumbCoverUrl(request):
    """台账封面只用缩略图，绝不回退到原图。"""

    def cover(order):
        thumb = _coverThumb(order)
        return resignMediaSrc(thumb, request) if thumb else None

    return cover


class LedgerView(AccountingView):
    def get(self, request):
        query = LedgerQuerySerializer(data=request.query_params)
        if not query.is_valid():
            return invalid(query, request)
        data = query.validated_data
        warmed = ledgerOrders().filter(ordered_on__year__gte=data["year_from"], ordered_on__year__lte=data["year_to"])
        prefetchCoverImageExistence(list(warmed))
        return ok(
            buildLedger(data["year_from"], data["year_to"], data.get("customer"), thumbCoverUrl(request)),
            request=request,
        )


class LedgerExportView(AccountingView):
    """按页面当前看到的订单和顺序导出带样式的 Excel。"""

    def post(self, request):
        serializer = LedgerExportSerializer(data=request.data)
        if not serializer.is_valid():
            return invalid(serializer, request)
        data = serializer.validated_data
        ledger = buildLedger(
            data["year_from"], data["year_to"], coverUrl=lambda o: extractRichFilesObjectName(_coverThumb(o))
        )
        content = buildLedgerWorkbook(ledger["groups"], data)
        response = HttpResponse(content, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        response["Content-Disposition"] = 'attachment; filename="ledger.xlsx"'
        return response


def _saveLedger(request, order, values):
    ledger, _ = OrderLedger.objects.get_or_create(order=order)
    before = snapshot(ledger, LEDGER_FIELDS)
    for key, value in values.items():
        setattr(ledger, key, value)
    ledger.save()
    recordAccountingAudit(
        request, "ledger", ledger, before, snapshot(ledger, LEDGER_FIELDS), action=AuditLog.Action.UPDATE, order=order
    )


class LedgerOrderView(AccountingView):
    def patch(self, request, order_id):
        order = ledgerOrders().filter(pk=order_id).first()
        if order is None:
            return notFound(request)
        serializer = LedgerUpdateSerializer(data=request.data)
        if not serializer.is_valid():
            return invalid(serializer, request)
        _saveLedger(request, order, serializer.validated_data)
        return ok({}, message="已保存", request=request)


class OrderPaymentsView(AccountingView):
    """一张订单的分批付款记录。"""

    def get(self, request, order_id):
        order = ledgerOrders().filter(pk=order_id).first()
        if order is None:
            return notFound(request)
        payments = list(Payment.objects.filter(order=order))
        vouchers = dict(
            AccountingAttachment.objects.filter(
                owner_type=AccountingAttachment.Owner.PAYMENT, owner_id__in=[p.id for p in payments]
            )
            .values_list("owner_id")
            .annotate(n=Count("id"))
            .order_by()
        )
        rows = PaymentSerializer(payments, many=True).data
        return ok({"items": [{**row, "voucher_count": vouchers.get(row["id"], 0)} for row in rows]}, request=request)

    def post(self, request, order_id):
        order = ledgerOrders().filter(pk=order_id).first()
        if order is None:
            return notFound(request)
        serializer = PaymentSerializer(data=request.data)
        if not serializer.is_valid():
            return invalid(serializer, request)
        with transaction.atomic():
            payment = serializer.save(order=order, created_by=request.user)
            recordAccountingAudit(
                request, "payment", payment, {}, snapshot(payment, ("paid_on", "amount", "remitter", "voucher_no", "account", "note")),
                action=AuditLog.Action.CREATE, order=order,
            )
        return ok(PaymentSerializer(payment).data, message="已添加", request=request, status=201)


class PaymentDetailView(RecordDetailView):
    serializerClass = PaymentSerializer
    kind = "payment"


class LedgerSettleView(AccountingView):
    def post(self, request):
        serializer = SettleSerializer(data=request.data)
        if not serializer.is_valid():
            return invalid(serializer, request)
        settled = serializer.validated_data["settled"]
        with transaction.atomic():
            orders = list(ledgerOrders().filter(pk__in=serializer.validated_data["order_ids"]))
            for order in orders:
                _saveLedger(
                    request,
                    order,
                    {
                        "settled": settled,
                        "settled_at": timezone.now() if settled else None,
                        "settled_by": request.user if settled else None,
                    },
                )
        return ok({"updated": len(orders)}, message="已保存", request=request)
