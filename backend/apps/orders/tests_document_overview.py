from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.boms.models import Bom
from apps.catalog.models import Customer
from apps.logistics.models import Shipment
from apps.orders.models import Order
from apps.ordersheets.models import Ordersheet
from apps.proformas.models import ProformaInvoice

User = get_user_model()


class DocumentOverviewTests(TestCase):
    def setUp(self):
        self.customer = Customer.objects.create(name="Overview C")
        self.admin = User.objects.create_user(username="ov_admin", password="pass", role="admin")
        self.order = self._order("OV-1", 1)
        self.client = APIClient()
        self.client.force_authenticate(self.admin)

    def _order(self, no, seq):
        return Order.objects.create(
            order_no=no,
            customer=self.customer,
            customer_seq=seq,
            delivery_date=date(2027, 1, 15),
            created_by=self.admin,
        )

    def _sheet(self, name="A", qty=100, spare=5, status="draft"):
        sheet = Ordersheet.objects.create(order=self.order, status=status)
        sheet.items.create(line_no=1, description=name, quantity=qty, spare_quantity=spare)
        return sheet

    def _pi(self, name="A", qty=105, status="draft"):
        pi = ProformaInvoice.objects.create(order=self.order, pi_no="PI-1", status=status)
        pi.items.create(line_no=1, model_name=name, quantity=qty, unit_price="1.5")
        return pi

    def _overview(self, client=None):
        res = (client or self.client).get(
            reverse("order_documents_overview", kwargs={"order_id": self.order.id})
        )
        self.assertEqual(res.status_code, 200, res.content)
        return {row["kind"]: row for row in res.json()["data"]}

    def _create(self, path, payload):
        return self.client.post(f"/api/orders/{self.order.id}/{path}/", payload, format="json")

    def test_empty_order_lists_four_documents(self):
        rows = self._overview()
        self.assertEqual(list(rows), ["ordersheet", "proforma", "bom", "shipment"])
        for row in rows.values():
            self.assertEqual((row["count"], row["latest"], row["sources"]), (0, None, []))

    def test_totals_and_sources(self):
        self._sheet()
        self._pi()
        bom = Bom.objects.create(order=self.order)
        bom.items.create(line_no=1, row_type="product", quantity=105)
        bom.items.create(line_no=2, row_type="item", quantity=3)
        rows = self._overview()
        sheet = rows["ordersheet"]["latest"]
        self.assertEqual(Decimal(sheet["quantity"]), 100)
        self.assertEqual(Decimal(sheet["spare_quantity"]), 5)
        self.assertEqual(Decimal(rows["proforma"]["latest"]["quantity"]), 105)
        self.assertEqual(rows["bom"]["latest"]["item_count"], 1)
        self.assertEqual(rows["bom"]["latest"]["material_count"], 1)
        self.assertEqual(Decimal(rows["bom"]["latest"]["quantity"]), 105)
        self.assertEqual([s["kind"] for s in rows["bom"]["sources"]], ["proforma", "ordersheet"])
        self.assertEqual(
            [s["kind"] for s in rows["shipment"]["sources"]], ["ordersheet", "proforma"]
        )

    def test_customer_sees_only_own_permitted_documents(self):
        self._sheet()
        other = Customer.objects.create(name="Other")
        own = User.objects.create_user(
            username="ov_own", password="pass", role="customer", customer=self.customer
        )
        stranger = User.objects.create_user(
            username="ov_other", password="pass", role="customer", customer=other
        )
        client = APIClient()
        client.force_authenticate(stranger)
        url = reverse("order_documents_overview", kwargs={"order_id": self.order.id})
        self.assertEqual(client.get(url).status_code, 404)
        client.force_authenticate(own)
        with patch(
            "apps.orders.document_overview.userHasPermission",
            side_effect=lambda _user, code: code == "ordersheet.view",
        ):
            rows = self._overview(client)
        self.assertEqual(list(rows), ["ordersheet"])
        self.assertEqual(rows["ordersheet"]["sources"], [])

    def test_confirmed_source_wins_over_newer_draft(self):
        self._sheet(name="Confirmed", status="confirmed")
        self._sheet(name="Newer draft")
        res = self._create("proforma-invoices", {"prefill_source": "ordersheet"})
        self.assertEqual(res.status_code, 201, res.content)
        item = res.json()["data"]["items"][0]
        self.assertEqual(item["model_name"], "Confirmed")
        self.assertEqual(Decimal(item["quantity"]), 105)

    def test_confirmed_source_listed_first(self):
        self._sheet(status="confirmed")
        self._pi()
        sources = self._overview()["bom"]["sources"]
        self.assertEqual([s["kind"] for s in sources], ["ordersheet", "proforma"])

    def test_bom_and_shipment_accept_either_source(self):
        self._sheet(name="From sheet")
        self._pi(name="From pi", qty=80)
        for path, name_key in (("boms", "part_name"), ("shipments", "description")):
            for source, name, qty in (
                ("ordersheet", "From sheet", 105),
                ("proforma", "From pi", 80),
            ):
                with self.subTest(path=path, source=source):
                    res = self._create(path, {"prefill_source": source, "transport_mode": "air"})
                    self.assertEqual(res.status_code, 201, res.content)
                    items = res.json()["data"]["items"]
                    self.assertEqual(len(items), 1)
                    self.assertEqual(items[0][name_key], name)
                    self.assertEqual(Decimal(items[0]["quantity"]), qty)

    def test_none_creates_blank_document(self):
        self._sheet()
        self._pi()
        for path in ("ordersheets", "proforma-invoices", "boms", "shipments"):
            with self.subTest(path=path):
                res = self._create(path, {"prefill_source": "none", "transport_mode": "air"})
                self.assertEqual(res.status_code, 201, res.content)
                self.assertEqual(res.json()["data"]["items"], [])

    def test_unknown_source_rejected(self):
        res = self._create("proforma-invoices", {"prefill_source": "bom"})
        self.assertEqual(res.status_code, 400, res.content)
        self.assertFalse(ProformaInvoice.objects.filter(order=self.order).exists())
        self.assertFalse(Shipment.objects.filter(order=self.order).exists())
