from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.orders.models import Order, OrderProductionReport
from apps.orders.views import PRODUCTION_DEFECT_TEMPLATE_PATH

User = get_user_model()


class OrderProductionReportApiTests(TestCase):
    def setUp(self):
        self.customer = Customer.objects.create(name="报工客户")
        self.admin = User.objects.create_user(username="pr_admin", password="pass", role="admin")
        self.production = User.objects.create_user(
            username="pr_prod", password="pass", role="production"
        )
        self.purchase = User.objects.create_user(
            username="pr_purchase", password="pass", role="purchase"
        )
        self.customer_user = User.objects.create_user(
            username="pr_cust",
            password="pass",
            role="customer",
            customer=self.customer,
        )
        self.order = Order.objects.create(
            order_no="88-001",
            customer=self.customer,
            customer_seq=1,
            delivery_date=date.today() + timedelta(days=30),
            start_date=date.today(),
            created_by=self.admin,
            current_stage="shipping",
        )
        self.client = APIClient()
        self.list_url = f"/api/orders/{self.order.id}/production-reports/"
        self.template_url = "/api/orders/production-defect-report-template/"

    def test_production_can_create_list_update_delete(self):
        self.client.force_authenticate(self.production)
        created = self.client.post(
            self.list_url,
            {
                "work_date": str(date.today()),
                "completed_qty": 100,
                "defect_qty": 5,
                "remark": "首批",
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.data["data"]["defect_rate"], 0.05)
        report_id = created.data["data"]["id"]

        same_day = self.client.post(
            self.list_url,
            {
                "work_date": str(date.today()),
                "completed_qty": 20,
                "defect_qty": 0,
            },
            format="json",
        )
        self.assertEqual(same_day.status_code, 201, same_day.data)

        listed = self.client.get(self.list_url)
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.data["data"]), 2)

        patched = self.client.patch(
            f"{self.list_url}{report_id}/",
            {"completed_qty": 80, "defect_qty": 8},
            format="json",
        )
        self.assertEqual(patched.status_code, 200, patched.data)
        self.assertEqual(patched.data["data"]["defect_rate"], 0.1)

        deleted = self.client.delete(f"{self.list_url}{report_id}/")
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(OrderProductionReport.objects.filter(order=self.order).count(), 1)

    def test_zero_completed_rejects_defect(self):
        self.client.force_authenticate(self.admin)
        res = self.client.post(
            self.list_url,
            {"work_date": str(date.today()), "completed_qty": 0, "defect_qty": 1},
            format="json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["code"], "VALIDATION_ERROR")

    def test_defect_greater_than_completed_rejected(self):
        self.client.force_authenticate(self.admin)
        res = self.client.post(
            self.list_url,
            {"work_date": str(date.today()), "completed_qty": 10, "defect_qty": 11},
            format="json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["code"], "VALIDATION_ERROR")

    def test_zero_completed_zero_defect_rate_null(self):
        self.client.force_authenticate(self.admin)
        res = self.client.post(
            self.list_url,
            {"work_date": str(date.today()), "completed_qty": 0, "defect_qty": 0},
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        self.assertIsNone(res.data["data"]["defect_rate"])

    def test_purchase_can_read_cannot_write_or_download(self):
        OrderProductionReport.objects.create(
            order=self.order,
            work_date=date.today(),
            completed_qty=10,
            defect_qty=1,
            created_by=self.admin,
        )
        self.client.force_authenticate(self.purchase)
        listed = self.client.get(self.list_url)
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.data["data"]), 1)

        created = self.client.post(
            self.list_url,
            {"work_date": str(date.today()), "completed_qty": 1, "defect_qty": 0},
            format="json",
        )
        self.assertEqual(created.status_code, 403)

        template = self.client.get(self.template_url)
        self.assertEqual(template.status_code, 403)

    def test_customer_forbidden(self):
        self.client.force_authenticate(self.customer_user)
        listed = self.client.get(self.list_url)
        self.assertEqual(listed.status_code, 403)
        created = self.client.post(
            self.list_url,
            {"work_date": str(date.today()), "completed_qty": 1, "defect_qty": 0},
            format="json",
        )
        self.assertEqual(created.status_code, 403)
        template = self.client.get(self.template_url)
        self.assertEqual(template.status_code, 403)

    def test_admin_downloads_template(self):
        self.assertTrue(PRODUCTION_DEFECT_TEMPLATE_PATH.is_file())
        self.client.force_authenticate(self.admin)
        res = self.client.get(self.template_url)
        self.assertEqual(res.status_code, 200)
        self.assertIn(
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            res["Content-Type"],
        )
        payload = b"".join(res.streaming_content)
        self.assertEqual(payload[:2], b"PK")
        self.assertEqual(len(payload), PRODUCTION_DEFECT_TEMPLATE_PATH.stat().st_size)
        disposition = res.get("Content-Disposition", "")
        self.assertIn("attachment", disposition)
        self.assertTrue(
            "RYSEN" in disposition or "不良改善报告" in disposition or "UTF-8" in disposition
        )

    def test_production_downloads_template(self):
        self.client.force_authenticate(self.production)
        res = self.client.get(self.template_url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(b"".join(res.streaming_content)[:2], b"PK")
