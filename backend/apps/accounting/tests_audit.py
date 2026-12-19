from apps.audit.models import AuditLog
from apps.audit.services import recordAudit
from apps.console.export_views import _rows

from .tests_base import AccountingTestCase


class _Request:
    def __init__(self, user):
        self.user = user
        self.META = {}
        self.request_id = ""


class AuditExportTests(AccountingTestCase):
    def test_audit_export_hides_accounting_values(self):
        request = _Request(self.admin)
        recordAudit(request, target_type="accounting_payment", target_id=1, changes={"amount": [None, "500.00"]})
        recordAudit(request, target_type="order", target_id=2, changes={"quantity": [1, 2]})
        rows = list(_rows("audit-logs", "zh-CN", AuditLog.objects.order_by("id")))
        self.assertIn("accounting_payment", rows[0])
        self.assertNotIn("500", " ".join(str(cell) for cell in rows[0][1:7]))
        self.assertIn("quantity", rows[1][6])
