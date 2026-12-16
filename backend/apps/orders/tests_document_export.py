import os
from datetime import date
from io import BytesIO
from unittest.mock import patch

import openpyxl
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.boms.models import Bom
from apps.catalog.models import Customer
from apps.logistics.models import Shipment
from apps.orders.models import Order, StageAttachment
from apps.ordersheets.models import Ordersheet
from apps.proformas.models import ProformaInvoice

User = get_user_model()


class DocumentExportTests(TestCase):
    def setUp(self):
        self.customer = Customer.objects.create(name="Export C")
        self.admin = User.objects.create_user(username="ex_admin", password="pass", role="admin")
        self.order = self._order("EX-1", 1)
        self.sheet = Ordersheet.objects.create(order=self.order)
        self.sheet.items.create(line_no=1, description="EXPORT-ROW", quantity=7)
        self.client = self._client(self.admin)

    def _client(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    def _order(self, no, seq):
        return Order.objects.create(
            order_no=no,
            customer=self.customer,
            customer_seq=seq,
            delivery_date=date(2027, 1, 15),
            created_by=self.admin,
        )

    def _get(self, kind, pk, client=None, order=None, **params):
        url = reverse(
            "order_document_export",
            kwargs={"order_id": (order or self.order).id, "kind": kind, "document_id": pk},
        )
        return (client or self.client).get(url, params)

    def _text(self, res):
        book = openpyxl.load_workbook(BytesIO(b"".join(res.streaming_content)))
        return " ".join(
            str(cell) for ws in book for row in ws.iter_rows(values_only=True) for cell in row if cell
        )

    def test_exports_latest_content_and_stores_nothing(self):
        res = self._get("ordersheet", self.sheet.id)
        self.assertEqual(res.status_code, 200)
        self.assertIn(".xlsx", res["Content-Disposition"])
        self.assertIn("EXPORT-ROW", self._text(res))
        self.sheet.items.update(description="CHANGED-ROW")
        self.assertIn("CHANGED-ROW", self._text(self._get("ordersheet", self.sheet.id)))
        self.assertFalse(StageAttachment.objects.exists())

    def test_exports_every_kind(self):
        pi = ProformaInvoice.objects.create(order=self.order, pi_no="PI-1")
        pi.items.create(line_no=1, model_name="M", quantity=7, unit_price="1.5")
        bom = Bom.objects.create(order=self.order, title="B")
        bom.items.create(line_no=1, row_type="product", part_name="P", quantity=7)
        shipments = [
            Shipment.objects.create(order=self.order, transport_mode=mode) for mode in ("air", "sea")
        ]
        for shipment in shipments:
            shipment.items.create(line_no=1, description="S", quantity=7)
        for kind, doc in [("proforma", pi), ("bom", bom), *(("shipment", s) for s in shipments)]:
            with self.subTest(kind=kind):
                res = self._get(kind, doc.id)
                self.assertEqual(res.status_code, 200)
                self.assertTrue(self._text(res))

    def test_pdf_preview_cleans_temp_file(self):
        paths = []

        def convert(path, name):
            self.assertTrue(os.path.getsize(path))
            paths.append(path)
            return b"%PDF-1.7"

        with patch("apps.orders.document_export.convert_to_pdf", side_effect=convert):
            res = self._get("ordersheet", self.sheet.id, **{"as": "pdf"})
        self.assertEqual(res["Content-Type"], "application/pdf")
        self.assertEqual(b"".join(res.streaming_content), b"%PDF-1.7")
        self.assertFalse(os.path.exists(paths[0]))
        with patch("apps.orders.document_export.convert_to_pdf", return_value=None):
            res = self._get("ordersheet", self.sheet.id, **{"as": "pdf"})
        self.assertEqual((res.status_code, res.data["code"]), (502, "DOCUMENT_PREVIEW_FAILED"))

    def test_view_permission_is_enough_and_required(self):
        user = User.objects.create_user(username="ex_prod", password="pass", role="production")
        client = self._client(user)
        with patch(
            "apps.orders.document_export.userHasPermission",
            side_effect=lambda _user, code: code == "ordersheet.view",
        ):
            self.assertEqual(self._get("ordersheet", self.sheet.id, client).status_code, 200)
            self.assertEqual(self._get("bom", 1, client).status_code, 403)

    def test_rejects_wrong_order_unknown_kind_and_empty(self):
        self.assertEqual(self._get("ordersheet", self.sheet.id, order=self._order("EX-2", 2)).status_code, 404)
        self.assertEqual(self._get("other", self.sheet.id).status_code, 404)
        empty = Ordersheet.objects.create(order=self.order)
        res = self._get("ordersheet", empty.id)
        self.assertEqual((res.status_code, res.data["code"]), (400, "DOCUMENT_NO_ITEMS"))

    def test_overview_lists_all_documents_newest_first(self):
        newer = Ordersheet.objects.create(order=self.order)
        res = self.client.get(reverse("order_documents_overview", kwargs={"order_id": self.order.id}))
        row = res.data["data"][0]
        self.assertEqual([doc["id"] for doc in row["documents"]], [newer.id, self.sheet.id])
        self.assertEqual(row["latest"]["id"], newer.id)
