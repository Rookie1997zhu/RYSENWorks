from django.db import transaction
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.models import AuditLog
from apps.audit.services import snapshot
from apps.common.oss_storage import scheduleStorageDeletesAfterCommit
from apps.common.permissions import IsAdminRole
from apps.common.response import fail, ok

from .audit import recordAccountingAudit
from .models import AccountingAttachment
from .serializers import invalid


class AccountingView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]


def notFound(request):
    return fail("NOT_FOUND", "记录不存在", request=request, status=404)


def createRecord(request, serializerClass, kind, order=None, **extra):
    serializer = serializerClass(data=request.data)
    if not serializer.is_valid():
        return invalid(serializer, request)
    with transaction.atomic():
        if order is not None:
            extra["order"] = order
        instance = serializer.save(**extra)
        fields = [f for f in serializerClass.Meta.fields if f != "id"]
        recordAccountingAudit(
            request, kind, instance, {}, snapshot(instance, fields), action=AuditLog.Action.CREATE, order=order
        )
    return ok(serializerClass(instance).data, message="已添加", request=request, status=201)


def removeAttachments(ownerType, ownerId):
    rows = AccountingAttachment.objects.filter(owner_type=ownerType, owner_id=ownerId)
    names = [row.file.name for row in rows if row.file]
    rows.delete()
    scheduleStorageDeletesAfterCommit(names)


class RecordDetailView(AccountingView):
    """单条会计记录的修改与删除，带审计。子类给 serializerClass 和 kind。"""

    serializerClass = None
    kind = ""

    def _find(self, pk):
        return self.serializerClass.Meta.model.objects.filter(pk=pk).first()

    def orderOf(self, instance):
        return getattr(instance, "order", None)

    def beforeDelete(self, instance):
        if self.kind in AccountingAttachment.Owner.values:
            removeAttachments(self.kind, instance.pk)

    def patch(self, request, pk):
        instance = self._find(pk)
        if instance is None:
            return notFound(request)
        serializer = self.serializerClass(instance, data=request.data, partial=True)
        if not serializer.is_valid():
            return invalid(serializer, request)
        fields = [f for f in self.serializerClass.Meta.fields if f != "id"]
        with transaction.atomic():
            before = snapshot(instance, fields)
            instance = serializer.save()
            recordAccountingAudit(
                request, self.kind, instance, before, snapshot(instance, fields),
                action=AuditLog.Action.UPDATE, order=self.orderOf(instance),
            )
        return ok(self.serializerClass(instance).data, message="已保存", request=request)

    def delete(self, request, pk):
        instance = self._find(pk)
        if instance is None:
            return notFound(request)
        fields = [f for f in self.serializerClass.Meta.fields if f != "id"]
        with transaction.atomic():
            recordAccountingAudit(
                request, self.kind, instance, snapshot(instance, fields), {},
                action=AuditLog.Action.DELETE, order=self.orderOf(instance),
            )
            self.beforeDelete(instance)
            instance.delete()
        return ok({}, message="已删除", request=request)
