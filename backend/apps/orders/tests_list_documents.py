from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.boms.models import Bom
from apps.catalog.models import Customer
from apps.orders.models import Order, StageAttachment
from apps.proformas.models import ProformaInvoice

User = get_user_model()


class OrderListDocumentFlagTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="docs_admin", password="x", role="admin")
        self.customer = Customer.objects.create(name="Docs Customer")
        self.order = Order.objects.create(
            order_no="DOCS-001",
            customer=self.customer,
            delivery_date=date(2026, 12, 18),
            created_by=self.admin,
        )

    def _row(self, user):
        client = APIClient()
        client.force_authenticate(user)
        response = client.get("/api/orders/", {"search": "DOCS-001"})
        self.assertEqual(response.status_code, 200)
        data = response.json()["data"]
        rows = data["items"]
        return rows[0]

    def test_flags_are_false_without_documents(self):
        row = self._row(self.admin)
        self.assertIs(row["has_bom"], False)
        self.assertIs(row["has_pi"], False)

    def test_flags_follow_each_document(self):
        Bom.objects.create(order=self.order, created_by=self.admin)
        row = self._row(self.admin)
        self.assertIs(row["has_bom"], True)
        self.assertIs(row["has_pi"], False)

        ProformaInvoice.objects.create(order=self.order, customer=self.customer, created_by=self.admin)
        row = self._row(self.admin)
        self.assertIs(row["has_pi"], True)

    def _upload(self, stage, zone):
        StageAttachment.objects.create(
            order=self.order,
            stage=stage,
            display_zone=zone,
            file="stage_files/test.xlsx",
            original_name="test.xlsx",
            uploaded_by=self.admin,
        )

    def test_uploaded_zone_files_count_as_present(self):
        self._upload(Order.Stage.PURCHASE, StageAttachment.DisplayZone.BOM)
        row = self._row(self.admin)
        self.assertIs(row["has_bom"], True)
        self.assertIs(row["has_pi"], False)

        self._upload(Order.Stage.ORDER, StageAttachment.DisplayZone.PROFORMA)
        self.assertIs(self._row(self.admin)["has_pi"], True)

    def test_ordinary_files_do_not_count(self):
        self._upload(Order.Stage.PURCHASE, StageAttachment.DisplayZone.PANEL)
        row = self._row(self.admin)
        self.assertIs(row["has_bom"], False)
        self.assertIs(row["has_pi"], False)

    def test_customer_account_gets_no_flags(self):
        Bom.objects.create(order=self.order, created_by=self.admin)
        buyer = User.objects.create_user(
            username="docs_buyer", password="x", role="customer", customer=self.customer
        )
        row = self._row(buyer)
        self.assertIsNone(row["has_bom"])
        self.assertIsNone(row["has_pi"])
