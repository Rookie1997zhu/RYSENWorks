from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.boms.models import Bom
from apps.catalog.models import Customer
from apps.logistics.models import Shipment
from apps.orders.models import Order, StageAttachment
from apps.ordersheets.models import Ordersheet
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

    KEYS = ("ordersheet_state", "pi_state", "bom_state", "shipment_state")

    def _states(self, user=None):
        row = self._row(user or self.admin)
        return tuple(row[key] for key in self.KEYS)

    def _createAll(self, **extra):
        return (
            Ordersheet.objects.create(order=self.order, created_by=self.admin, **extra),
            ProformaInvoice.objects.create(order=self.order, customer=self.customer, created_by=self.admin, **extra),
            Bom.objects.create(order=self.order, created_by=self.admin, **extra),
        )

    def test_missing_without_documents(self):
        self.assertEqual(self._states(), ("missing",) * 4)

    def test_created_but_unconfirmed_is_draft_not_done(self):
        self._createAll()
        Shipment.objects.create(order=self.order, created_by=self.admin)
        self.assertEqual(self._states(), ("draft",) * 4)

    def test_confirmed_or_generated_is_done(self):
        self._createAll(status="confirmed")
        Shipment.objects.create(order=self.order, created_by=self.admin, generation_status="done")
        self.assertEqual(self._states(), ("done",) * 4)

    def _upload(self, stage, zone):
        StageAttachment.objects.create(
            order=self.order,
            stage=stage,
            display_zone=zone,
            file="stage_files/test.xlsx",
            original_name="test.xlsx",
            uploaded_by=self.admin,
        )

    def test_uploaded_zone_files_count_as_done(self):
        self._upload(Order.Stage.ORDER, StageAttachment.DisplayZone.ORDERSHEET)
        self._upload(Order.Stage.ORDER, StageAttachment.DisplayZone.PROFORMA)
        self._upload(Order.Stage.PURCHASE, StageAttachment.DisplayZone.BOM)
        self.assertEqual(self._states(), ("done", "done", "done", "missing"))

    def test_unconfirmed_document_stays_draft_even_with_uploaded_file(self):
        Bom.objects.create(order=self.order, created_by=self.admin)
        self._upload(Order.Stage.PURCHASE, StageAttachment.DisplayZone.BOM)
        self.assertEqual(self._states()[2], "draft")

    def test_ordinary_files_do_not_count(self):
        self._upload(Order.Stage.PURCHASE, StageAttachment.DisplayZone.PANEL)
        self.assertEqual(self._states(), ("missing",) * 4)

    def test_customer_account_gets_no_states(self):
        self._createAll()
        buyer = User.objects.create_user(
            username="docs_buyer", password="x", role="customer", customer=self.customer
        )
        self.assertEqual(self._states(buyer), (None,) * 4)
