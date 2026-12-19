from django.test import TestCase

from apps.console.storage_scan import KNOWN_PREFIXES, referencedObjectNames

from .models import AccountingAttachment


class StorageScanTests(TestCase):
    def test_accounting_vouchers_are_not_orphans(self):
        AccountingAttachment.objects.create(
            owner_type="expense", owner_id=1, file="accounting/2026/12/r.pdf", original_name="r.pdf"
        )
        self.assertIn("accounting/2026/12/r.pdf", referencedObjectNames())
        self.assertIn("accounting", KNOWN_PREFIXES)
