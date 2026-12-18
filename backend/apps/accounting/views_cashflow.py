from django.db import transaction

from apps.audit.models import AuditLog
from apps.audit.services import snapshot
from apps.common.response import fail, ok

from .audit import recordAccountingAudit
from .cashflow import accountRows, unassigned
from .models import AccountingSettings, CashEntry
from .serializers import (
    TRANSFER_LOCKED,
    AccountingSettingsSerializer,
    CashEntrySerializer,
    CashEntryCreateSerializer,
    CashflowQuerySerializer,
    invalid,
)
from .views_base import AccountingView, RecordDetailView, notFound, removeAttachments

ENTRY_FIELDS = [f for f in CashEntrySerializer.Meta.fields if f != "id"]
SETTINGS_FIELDS = AccountingSettingsSerializer.Meta.fields


class CashflowView(AccountingView):
    def get(self, request):
        query = CashflowQuerySerializer(data=request.query_params)
        if not query.is_valid():
            return invalid(query, request)
        data = query.validated_data
        flow = accountRows(data["account"], data["year"], data.get("month"))
        hint = unassigned()
        return ok({**flow, "unassigned": {"count": hint["count"], "amount": hint["amount"]}}, request=request)


class UnassignedView(AccountingView):
    def get(self, request):
        return ok(unassigned(), request=request)


class EntryListView(AccountingView):
    def post(self, request):
        serializer = CashEntryCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return invalid(serializer, request)
        values = dict(serializer.validated_data)
        target = values.pop("to_account", None)
        with transaction.atomic():
            if target:
                values["direction"] = CashEntry.Direction.OUT
            entry = CashEntry.objects.create(created_by=request.user, **values)
            created = [entry]
            if target:
                other = CashEntry.objects.create(
                    created_by=request.user, **{**values, "account": target, "direction": CashEntry.Direction.IN},
                    pair=entry,
                )
                entry.pair = other
                entry.save(update_fields=["pair"])
                created.append(other)
            for row in created:
                recordAccountingAudit(
                    request, "entry", row, {}, snapshot(row, ENTRY_FIELDS), action=AuditLog.Action.CREATE
                )
        return ok(CashEntrySerializer(entry).data, message="已添加", request=request, status=201)


class EntryDetailView(RecordDetailView):
    serializerClass = CashEntrySerializer
    kind = "entry"

    def patch(self, request, pk):
        entry = self._find(pk)
        if entry is not None and entry.kind == CashEntry.Kind.TRANSFER:
            return fail(TRANSFER_LOCKED, "账户互转不能修改，请删除后重新录入", request=request)
        return super().patch(request, pk)

    def delete(self, request, pk):
        entry = self._find(pk)
        if entry is None:
            return notFound(request)
        rows = [entry] + ([entry.pair] if entry.pair_id else [])
        with transaction.atomic():
            for row in rows:
                recordAccountingAudit(
                    request, "entry", row, snapshot(row, ENTRY_FIELDS), {}, action=AuditLog.Action.DELETE
                )
                removeAttachments("entry", row.pk)
            CashEntry.objects.filter(pk__in=[row.pk for row in rows]).delete()
        return ok({}, message="已删除", request=request)


class SettingsView(AccountingView):
    def get(self, request):
        return ok(AccountingSettingsSerializer(AccountingSettings.load()).data, request=request)

    def put(self, request):
        current = AccountingSettings.load()
        serializer = AccountingSettingsSerializer(current, data=request.data)
        if not serializer.is_valid():
            return invalid(serializer, request)
        with transaction.atomic():
            before = snapshot(current, SETTINGS_FIELDS)
            current = serializer.save()
            recordAccountingAudit(
                request, "settings", current, before, snapshot(current, SETTINGS_FIELDS), action=AuditLog.Action.UPDATE
            )
        return ok(AccountingSettingsSerializer(current).data, message="已保存", request=request)
