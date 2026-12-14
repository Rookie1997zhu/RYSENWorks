from django.db import transaction
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.audit.services import snapshot
from apps.common.response import ok
from apps.orders.rich_media_urls import prefetchCoverImageExistence
from apps.orders.serializers import OrderListSerializer

from .audit import recordAccountingAudit
from .ledger import buildLedger, ledgerOrders
from .models import OrderLedger
from .serializers import (
    LedgerQuerySerializer,
    LedgerUpdateSerializer,
    PaymentSerializer,
    SettleSerializer,
    ShipmentSerializer,
    invalid,
)
from .views_base import AccountingView, RecordDetailView, createRecord, notFound

LEDGER_FIELDS = ("amount_override", "note", "settled")


class LedgerView(AccountingView):
    def get(self, request):
        query = LedgerQuerySerializer(data=request.query_params)
        if not query.is_valid():
            return invalid(query, request)
        data = query.validated_data
        covers = OrderListSerializer(context={"request": request})
        warmed = ledgerOrders().filter(ordered_on__year__gte=data["year_from"], ordered_on__year__lte=data["year_to"])
        prefetchCoverImageExistence(list(warmed))
        return ok(
            buildLedger(data["year_from"], data["year_to"], data.get("customer"), covers.get_cover_image_url),
            request=request,
        )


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


class OrderPaymentsView(AccountingView):
    def get(self, request, order_id):
        order = ledgerOrders().filter(pk=order_id).first()
        if order is None:
            return notFound(request)
        return ok({"items": PaymentSerializer(order.payments.all(), many=True).data}, request=request)

    def post(self, request, order_id):
        order = ledgerOrders().filter(pk=order_id).first()
        if order is None:
            return notFound(request)
        return createRecord(request, PaymentSerializer, "payment", order=order, created_by=request.user)


class OrderShipmentsView(AccountingView):
    def post(self, request, order_id):
        order = ledgerOrders().filter(pk=order_id).first()
        if order is None:
            return notFound(request)
        return createRecord(request, ShipmentSerializer, "shipment", order=order)


class PaymentDetailView(RecordDetailView):
    serializerClass = PaymentSerializer
    kind = "payment"


class ShipmentDetailView(RecordDetailView):
    serializerClass = ShipmentSerializer
    kind = "shipment"
