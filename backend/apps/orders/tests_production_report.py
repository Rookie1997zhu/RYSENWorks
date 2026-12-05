from datetime import date, timedelta
from importlib import import_module

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.material_arrivals.models import ArrivalRow
from apps.orders.models import (
    Order,
    OrderProductionReport,
    OrderQualityInspection,
    OrderStageTransition,
)
from apps.orders.serializers import computeInspectionDefectRate
from apps.orders.views import PRODUCTION_DEFECT_TEMPLATE_PATH, PRODUCTION_DEFECT_TEMPLATE_ZH_PATH

User = get_user_model()
migration = import_module("apps.orders.migrations.0021_quality_inspection")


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
                "remark": "首批",
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.assertNotIn("defect_qty", created.data["data"])
        self.assertNotIn("defect_rate", created.data["data"])
        report_id = created.data["data"]["id"]

        same_day = self.client.post(
            self.list_url,
            {"work_date": str(date.today()), "completed_qty": 20},
            format="json",
        )
        self.assertEqual(same_day.status_code, 201, same_day.data)

        listed = self.client.get(self.list_url)
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.data["data"]), 2)

        patched = self.client.patch(
            f"{self.list_url}{report_id}/",
            {"completed_qty": 80},
            format="json",
        )
        self.assertEqual(patched.status_code, 200, patched.data)
        self.assertEqual(patched.data["data"]["completed_qty"], 80)

        deleted = self.client.delete(f"{self.list_url}{report_id}/")
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(OrderProductionReport.objects.filter(order=self.order).count(), 1)

    def test_zero_completed_is_allowed(self):
        self.client.force_authenticate(self.admin)
        res = self.client.post(
            self.list_url,
            {"work_date": str(date.today()), "completed_qty": 0},
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["data"]["completed_qty"], 0)

    def test_defect_qty_is_rejected(self):
        self.client.force_authenticate(self.admin)
        res = self.client.post(
            self.list_url,
            {"work_date": str(date.today()), "completed_qty": 10, "defect_qty": 1},
            format="json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["code"], "VALIDATION_ERROR")

    def test_purchase_can_read_cannot_write_or_download(self):
        OrderProductionReport.objects.create(
            order=self.order,
            work_date=date.today(),
            completed_qty=10,
            created_by=self.admin,
        )
        self.client.force_authenticate(self.purchase)
        listed = self.client.get(self.list_url)
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.data["data"]), 1)

        created = self.client.post(
            self.list_url,
            {"work_date": str(date.today()), "completed_qty": 1},
            format="json",
        )
        self.assertEqual(created.status_code, 403)

        template = self.client.get(self.template_url)
        self.assertEqual(template.status_code, 403)
        template_zh = self.client.get(f"{self.template_url}?lang=zh")
        self.assertEqual(template_zh.status_code, 403)

    def test_customer_forbidden(self):
        self.client.force_authenticate(self.customer_user)
        listed = self.client.get(self.list_url)
        self.assertEqual(listed.status_code, 403)
        created = self.client.post(
            self.list_url,
            {"work_date": str(date.today()), "completed_qty": 1},
            format="json",
        )
        self.assertEqual(created.status_code, 403)
        template = self.client.get(self.template_url)
        self.assertEqual(template.status_code, 403)
        template_zh = self.client.get(f"{self.template_url}?lang=zh")
        self.assertEqual(template_zh.status_code, 403)

    def test_admin_downloads_template(self):
        self.assertTrue(PRODUCTION_DEFECT_TEMPLATE_PATH.is_file())
        self.assertTrue(PRODUCTION_DEFECT_TEMPLATE_ZH_PATH.is_file())
        self.client.force_authenticate(self.admin)
        res = self.client.get(self.template_url)
        self.assertEqual(res.status_code, 200)
        self.assertIn(
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            res["Content-Type"],
        )
        payload = b"".join(res.streaming_content)
        self.assertEqual(payload, PRODUCTION_DEFECT_TEMPLATE_PATH.read_bytes())
        disposition = res.get("Content-Disposition", "")
        self.assertIn("attachment", disposition)

        korean = self.client.get(f"{self.template_url}?lang=ko")
        self.assertEqual(b"".join(korean.streaming_content), PRODUCTION_DEFECT_TEMPLATE_PATH.read_bytes())

        chinese = self.client.get(f"{self.template_url}?lang=zh")
        self.assertEqual(chinese.status_code, 200)
        chinese_payload = b"".join(chinese.streaming_content)
        self.assertEqual(chinese_payload[:2], b"PK")
        self.assertEqual(chinese_payload, PRODUCTION_DEFECT_TEMPLATE_ZH_PATH.read_bytes())
        self.assertNotEqual(chinese_payload, payload)

        invalid = self.client.get(f"{self.template_url}?lang=en")
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(invalid.data["code"], "VALIDATION_ERROR")

    def test_production_downloads_template(self):
        self.client.force_authenticate(self.production)
        res = self.client.get(self.template_url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(b"".join(res.streaming_content)[:2], b"PK")


class OrderQualityInspectionApiTests(TestCase):
    def setUp(self):
        self.customer = Customer.objects.create(name="质检客户")
        self.admin = User.objects.create_user(username="qc_admin", password="pass", role="admin")
        self.production = User.objects.create_user(
            username="qc_prod", password="pass", role="production"
        )
        self.purchase = User.objects.create_user(
            username="qc_purchase", password="pass", role="purchase"
        )
        self.customer_user = User.objects.create_user(
            username="qc_cust",
            password="pass",
            role="customer",
            customer=self.customer,
        )
        self.order = Order.objects.create(
            order_no="88-002",
            customer=self.customer,
            customer_seq=1,
            delivery_date=date.today() + timedelta(days=30),
            start_date=date.today(),
            created_by=self.admin,
            current_stage="production",
        )
        self.client = APIClient()
        self.list_url = f"/api/orders/{self.order.id}/quality-inspections/"

    def test_incoming_does_not_need_yield(self):
        self.client.force_authenticate(self.production)
        created = self.client.post(
            self.list_url,
            {
                "work_date": str(date.today()),
                "kind": "incoming",
                "part_name": "钢板",
                "inspected_qty": 100,
                "defect_qty": 3,
                "remark": "来料划伤",
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.data["data"]["inspected_qty"], 100)
        self.assertEqual(created.data["data"]["defect_rate"], 0.03)
        self.assertEqual(OrderProductionReport.objects.filter(order=self.order).count(), 0)

        same_day = self.client.post(
            self.list_url,
            {
                "work_date": str(date.today()),
                "kind": "finished",
                "inspected_qty": 100,
                "defect_qty": 5,
            },
            format="json",
        )
        self.assertEqual(same_day.status_code, 201, same_day.data)
        self.assertEqual(same_day.data["data"]["defect_rate"], 0.05)
        listed = self.client.get(self.list_url)
        self.assertEqual(len(listed.data["data"]), 2)

    def test_incoming_requires_total_and_part_name(self):
        self.client.force_authenticate(self.admin)
        missing_total = self.client.post(
            self.list_url,
            {
                "work_date": str(date.today()),
                "kind": "incoming",
                "part_name": "钢板",
                "defect_qty": 1,
            },
            format="json",
        )
        self.assertEqual(missing_total.status_code, 400)
        self.assertEqual(missing_total.data["code"], "VALIDATION_ERROR")

        too_many = self.client.post(
            self.list_url,
            {
                "work_date": str(date.today()),
                "kind": "incoming",
                "part_name": "钢板",
                "inspected_qty": 10,
                "defect_qty": 11,
            },
            format="json",
        )
        self.assertEqual(too_many.status_code, 400)
        self.assertEqual(too_many.data["code"], "VALIDATION_ERROR")

        blank = self.client.post(
            self.list_url,
            {
                "work_date": str(date.today()),
                "kind": "incoming",
                "part_name": "  ",
                "defect_qty": 1,
            },
            format="json",
        )
        self.assertEqual(blank.status_code, 400)
        self.assertEqual(blank.data["code"], "VALIDATION_ERROR")

    def test_finished_defect_greater_than_inspected_rejected(self):
        self.client.force_authenticate(self.admin)
        res = self.client.post(
            self.list_url,
            {
                "work_date": str(date.today()),
                "kind": "finished",
                "inspected_qty": 10,
                "defect_qty": 11,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["code"], "VALIDATION_ERROR")

    def test_finished_zero_inspected_rejects_defect(self):
        self.client.force_authenticate(self.admin)
        res = self.client.post(
            self.list_url,
            {
                "work_date": str(date.today()),
                "kind": "finished",
                "inspected_qty": 0,
                "defect_qty": 1,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["code"], "VALIDATION_ERROR")

    def test_finished_rejects_part_name(self):
        self.client.force_authenticate(self.admin)
        res = self.client.post(
            self.list_url,
            {
                "work_date": str(date.today()),
                "kind": "finished",
                "part_name": "钢板",
                "inspected_qty": 10,
                "defect_qty": 1,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["code"], "VALIDATION_ERROR")

    def test_purchase_can_read_cannot_write(self):
        OrderQualityInspection.objects.create(
            order=self.order,
            work_date=date.today(),
            kind=OrderQualityInspection.Kind.INCOMING,
            part_name="纸箱",
            defect_qty=2,
            created_by=self.admin,
        )
        self.client.force_authenticate(self.purchase)
        listed = self.client.get(self.list_url)
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.data["data"]), 1)
        created = self.client.post(
            self.list_url,
            {
                "work_date": str(date.today()),
                "kind": "incoming",
                "part_name": "螺丝",
                "defect_qty": 1,
            },
            format="json",
        )
        self.assertEqual(created.status_code, 403)

    def test_customer_forbidden(self):
        self.client.force_authenticate(self.customer_user)
        listed = self.client.get(self.list_url)
        self.assertEqual(listed.status_code, 403)
        created = self.client.post(
            self.list_url,
            {
                "work_date": str(date.today()),
                "kind": "incoming",
                "part_name": "螺丝",
                "defect_qty": 1,
            },
            format="json",
        )
        self.assertEqual(created.status_code, 403)

    def test_legacy_inspected_qty_preserves_old_rate(self):
        inspected = migration.legacyFinishedInspectedQty(100, 5)
        self.assertEqual(inspected, 100)
        self.assertEqual(computeInspectionDefectRate("finished", inspected, 5), round(5 / 100, 6))
        self.assertEqual(migration.legacyFinishedInspectedQty(0, 3), 3)
        self.assertEqual(computeInspectionDefectRate("incoming", 100, 5), round(5 / 100, 6))


class ProductionActivityStageAdvanceTests(TestCase):
    def setUp(self):
        self.customer = Customer.objects.create(name="填报推进客户")
        self.admin = User.objects.create_user(username="adv_admin", password="pass", role="admin")
        self.production = User.objects.create_user(
            username="adv_prod", password="pass", role="production"
        )
        self.client = APIClient()
        self.client.force_authenticate(self.production)

    def _order(self, order_no, stage):
        return Order.objects.create(
            order_no=order_no,
            customer=self.customer,
            customer_seq=Order.objects.filter(customer=self.customer).count() + 1,
            delivery_date=date.today() + timedelta(days=20),
            start_date=date.today(),
            created_by=self.admin,
            current_stage=stage,
        )

    def test_production_report_advances_warehouse_to_production(self):
        order = self._order("ADV-PR-1", Order.Stage.WAREHOUSE)
        res = self.client.post(
            f"/api/orders/{order.id}/production-reports/",
            {"work_date": str(date.today()), "completed_qty": 5},
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        order.refresh_from_db()
        self.assertEqual(order.current_stage, Order.Stage.PRODUCTION)
        self.assertEqual(
            OrderStageTransition.objects.filter(
                order=order,
                to_stage=Order.Stage.PRODUCTION,
                kind=OrderStageTransition.Kind.ADVANCE,
            ).count(),
            1,
        )

    def test_quality_inspection_advances_purchase_to_production(self):
        order = self._order("ADV-QC-1", Order.Stage.PURCHASE)
        res = self.client.post(
            f"/api/orders/{order.id}/quality-inspections/",
            {
                "work_date": str(date.today()),
                "kind": "finished",
                "inspected_qty": 10,
                "defect_qty": 0,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        order.refresh_from_db()
        self.assertEqual(order.current_stage, Order.Stage.PRODUCTION)

    def test_report_on_production_does_not_duplicate_transition(self):
        order = self._order("ADV-PR-2", Order.Stage.PRODUCTION)
        before = OrderStageTransition.objects.filter(order=order).count()
        res = self.client.post(
            f"/api/orders/{order.id}/production-reports/",
            {"work_date": str(date.today()), "completed_qty": 1},
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        order.refresh_from_db()
        self.assertEqual(order.current_stage, Order.Stage.PRODUCTION)
        self.assertEqual(OrderStageTransition.objects.filter(order=order).count(), before)

    def test_report_on_shipping_does_not_rollback(self):
        order = self._order("ADV-PR-3", Order.Stage.SHIPPING)
        res = self.client.post(
            f"/api/orders/{order.id}/production-reports/",
            {"work_date": str(date.today()), "completed_qty": 1},
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        order.refresh_from_db()
        self.assertEqual(order.current_stage, Order.Stage.SHIPPING)


class ShortageInProductionFlagTests(TestCase):
    def setUp(self):
        self.customer = Customer.objects.create(name="缺料投产客户")
        self.admin = User.objects.create_user(username="sip_admin", password="pass", role="admin")
        self.client = APIClient()
        self.client.force_authenticate(self.admin)
        self.order = Order.objects.create(
            order_no="SIP-001",
            customer=self.customer,
            customer_seq=1,
            delivery_date=date.today() + timedelta(days=10),
            start_date=date.today(),
            created_by=self.admin,
            current_stage=Order.Stage.PRODUCTION,
        )

    def _arrival(self, status, part_name="零件", row_no=1):
        ArrivalRow.objects.create(
            customer_order_no=self.order.order_no,
            part_name=part_name,
            status=status,
            row_no=row_no,
        )

    def test_shortage_true_when_incomplete_and_both_activities(self):
        self._arrival(ArrivalRow.Status.COMPLETE, "A", 1)
        self._arrival(ArrivalRow.Status.PENDING, "B", 2)
        OrderProductionReport.objects.create(
            order=self.order,
            work_date=date.today(),
            completed_qty=1,
            created_by=self.admin,
        )
        OrderQualityInspection.objects.create(
            order=self.order,
            work_date=date.today(),
            kind=OrderQualityInspection.Kind.FINISHED,
            inspected_qty=10,
            defect_qty=0,
            created_by=self.admin,
        )
        detail = self.client.get(f"/api/orders/{self.order.id}/")
        self.assertEqual(detail.status_code, 200, detail.data)
        self.assertTrue(detail.data["data"]["shortage_in_production"])

    def test_shortage_false_when_arrivals_complete(self):
        self._arrival(ArrivalRow.Status.COMPLETE, "A", 1)
        self._arrival(ArrivalRow.Status.COMPLETE, "B", 2)
        OrderProductionReport.objects.create(
            order=self.order,
            work_date=date.today(),
            completed_qty=1,
            created_by=self.admin,
        )
        OrderQualityInspection.objects.create(
            order=self.order,
            work_date=date.today(),
            kind=OrderQualityInspection.Kind.FINISHED,
            inspected_qty=10,
            defect_qty=0,
            created_by=self.admin,
        )
        detail = self.client.get(f"/api/orders/{self.order.id}/")
        self.assertFalse(detail.data["data"]["shortage_in_production"])

    def test_shortage_false_without_quality_or_without_arrivals(self):
        OrderProductionReport.objects.create(
            order=self.order,
            work_date=date.today(),
            completed_qty=1,
            created_by=self.admin,
        )
        detail = self.client.get(f"/api/orders/{self.order.id}/")
        self.assertFalse(detail.data["data"]["shortage_in_production"])

        self._arrival(ArrivalRow.Status.PENDING, "A", 1)
        detail2 = self.client.get(f"/api/orders/{self.order.id}/")
        self.assertFalse(detail2.data["data"]["shortage_in_production"])
