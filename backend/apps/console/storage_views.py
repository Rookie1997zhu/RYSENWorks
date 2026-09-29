from apps.common.response import fail, ok
from apps.console.storage_scan import StorageScanBusy, enqueueStorageScan, latestStoragePayload
from apps.console.views import ConsoleAdminView


class StorageReportView(ConsoleAdminView):
    def get(self, request):
        return ok(latestStoragePayload(), request=request)


class StorageScanCreateView(ConsoleAdminView):
    def post(self, request):
        try:
            report = enqueueStorageScan()
        except StorageScanBusy:
            return fail("STORAGE_SCAN_IN_PROGRESS", "已有存储统计正在进行", request=request, status=409)
        return ok(
            {"id": report.id, "status": report.status},
            message="已加入统计队列",
            request=request,
            status=202,
        )
