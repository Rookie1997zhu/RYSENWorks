from datetime import date
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.orders.models import Order
from apps.proformas.models import ProformaInvoice

User = get_user_model()


class ConsoleMonitorTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="admin", password="x", role="admin")
        self.staff = User.objects.create_user(username="staff", password="x", role="purchase")
        self.client.force_authenticate(self.admin)

    def test_non_admin_forbidden(self):
        self.client.force_authenticate(self.staff)
        for url in (
            "/api/console/monitor/health/",
            "/api/console/monitor/queues/",
            "/api/console/monitor/document-failures/",
        ):
            self.assertEqual(self.client.get(url).status_code, 403, url)

    def test_health_reports_each_service(self):
        res = self.client.get("/api/console/monitor/health/")
        self.assertEqual(res.status_code, 200)
        services = res.data["data"]["services"]
        self.assertTrue(services["database"]["ok"])
        for name in ("redis", "gotenberg", "oss", "scheduler"):
            self.assertIn("ok", services[name])
        self.assertIn("backup", res.data["data"])

    def test_invalid_queue_rejected(self):
        res = self.client.get("/api/console/monitor/failed-jobs/", {"queue": "nope"})
        self.assertEqual(res.status_code, 400)

    def _failedProforma(self):
        customer = Customer.objects.create(name="ACME")
        order = Order.objects.create(
            order_no="T-001",
            customer=customer,
            customer_seq=1,
            delivery_date=date.today(),
            created_by=self.admin,
        )
        return ProformaInvoice.objects.create(
            order=order,
            customer=customer,
            pi_no="PI-1",
            generation_status="failed",
            generation_error="boom",
        )

    def test_document_failure_list_and_retry(self):
        proforma = self._failedProforma()
        res = self.client.get("/api/console/monitor/document-failures/")
        self.assertEqual(res.status_code, 200)
        item = res.data["data"]["items"][0]
        self.assertEqual((item["kind"], item["id"], item["order_no"]), ("proforma", proforma.id, "T-001"))

        with mock.patch("apps.proformas.tasks.enqueue_proforma_document_generation") as enqueue:
            res = self.client.post(f"/api/console/monitor/document-failures/proforma/{proforma.id}/retry/")
        self.assertEqual(res.status_code, 200)
        enqueue.assert_called_once_with(proforma.id, self.admin.id)
        proforma.refresh_from_db()
        self.assertEqual(proforma.generation_status, "pending")

        res = self.client.post(f"/api/console/monitor/document-failures/proforma/{proforma.id}/retry/")
        self.assertEqual(res.status_code, 409)

    def test_retry_unknown_kind(self):
        res = self.client.post("/api/console/monitor/document-failures/nope/1/retry/")
        self.assertEqual(res.status_code, 400)
