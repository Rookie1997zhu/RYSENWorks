from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.approvals.models import ApprovalRequest
from apps.catalog.models import Customer
from apps.material_arrivals.models import ArrivalRow
from apps.orders.models import Order, OrderQualityInspection, OrderStageTransition
from apps.orders.workspace_summary import (
    buildWorkspaceSummary,
    naturalWeekBounds,
    pickLatestPiIds,
    sumPiAmount,
)
from apps.proformas.models import ProformaInvoice

User = get_user_model()


class WorkspaceSummaryHelpersTests(TestCase):
    def test_natural_week_monday_sunday(self):
        # 2026-11-16 is Monday
        start, end = naturalWeekBounds(date(2026, 11, 16))
        self.assertEqual(start, date(2026, 11, 16))
        self.assertEqual(end, date(2026, 11, 22))
        # Wednesday
        start, end = naturalWeekBounds(date(2026, 11, 18))
        self.assertEqual(start, date(2026, 11, 16))
        self.assertEqual(end, date(2026, 11, 22))


class WorkspaceSummaryApiTests(TestCase):
    def setUp(self):
        self.customer = Customer.objects.create(name="WS客户")
        self.admin = User.objects.create_user(username="ws_admin", password="pass", role="admin")
        self.staff = User.objects.create_user(
            username="ws_staff", password="pass", role="production"
        )
        self.customer_user = User.objects.create_user(
            username="ws_cust",
            password="pass",
            role="customer",
            customer=self.customer,
        )
        self.today = date(2026, 11, 18)
        self.client = APIClient()

    def _create_order(self, *, order_no, stage, delivery_offset=10, seq=1, created_at=None):
        order = Order.objects.create(
            order_no=order_no,
            name=f"名称-{order_no}",
            customer=self.customer,
            customer_seq=seq,
            delivery_date=self.today + timedelta(days=delivery_offset),
            start_date=self.today,
            current_stage=stage,
            created_by=self.admin,
        )
        if created_at is not None:
            Order.objects.filter(pk=order.pk).update(created_at=created_at)
            order.refresh_from_db()
        return order

    def test_admin_amount_staff_stripped_and_metrics(self):
        week_start, _ = naturalWeekBounds(self.today)
        created = timezone.make_aware(datetime.combine(week_start, datetime.min.time()))
        active_wh = self._create_order(
            order_no="WS-WH",
            stage=Order.Stage.WAREHOUSE,
            seq=1,
            created_at=created,
        )
        active_pur = self._create_order(
            order_no="WS-PUR",
            stage=Order.Stage.PURCHASE,
            seq=2,
            delivery_offset=-1,
            created_at=created,
        )
        self._create_order(
            order_no="WS-DONE",
            stage=Order.Stage.DONE,
            seq=3,
            created_at=created,
        )
        older = timezone.make_aware(
            datetime.combine(week_start - timedelta(days=7), datetime.min.time())
        )
        self._create_order(
            order_no="WS-PROD",
            stage=Order.Stage.PRODUCTION,
            seq=4,
            created_at=older,
        )
        self._create_order(
            order_no="WS-SHIP",
            stage=Order.Stage.SHIPPING,
            seq=5,
            created_at=older,
        )

        draft = ProformaInvoice.objects.create(
            order=active_wh, customer=self.customer, status=ProformaInvoice.Status.DRAFT
        )
        draft.items.create(
            line_no=1,
            quantity=Decimal("2"),
            unit_price=Decimal("100"),
        )
        confirmed = ProformaInvoice.objects.create(
            order=active_wh,
            customer=self.customer,
            status=ProformaInvoice.Status.CONFIRMED,
        )
        confirmed.items.create(
            line_no=1,
            quantity=Decimal("3"),
            unit_price=Decimal("50"),
        )
        # older confirmed should lose to newer confirmed if we create another — only one confirmed

        ArrivalRow.objects.create(
            customer_order_no="WS-WH",
            part_name="A",
            status=ArrivalRow.Status.COMPLETE,
            row_no=1,
        )
        ArrivalRow.objects.create(
            customer_order_no="WS-PUR",
            part_name="B",
            status=ArrivalRow.Status.PARTIAL,
            row_no=2,
        )

        OrderQualityInspection.objects.create(
            order=active_wh,
            work_date=self.today,
            kind=OrderQualityInspection.Kind.INCOMING,
            part_name="零件",
            inspected_qty=1,
            created_by=self.admin,
        )

        ApprovalRequest.objects.create(
            form_type=ApprovalRequest.FormType.LEAVE,
            status=ApprovalRequest.Status.APPROVED,
            doc_no="LV-001",
            applicant=self.staff,
            title="休假",
            start_date=self.today - timedelta(days=1),
            end_date=self.today + timedelta(days=1),
            leave_days=Decimal("3"),
        )
        ApprovalRequest.objects.create(
            form_type=ApprovalRequest.FormType.EXPENSE,
            status=ApprovalRequest.Status.PENDING,
            doc_no="EX-001",
            applicant=self.staff,
            title="费用",
            amount=Decimal("10"),
        )
        ApprovalRequest.objects.create(
            form_type=ApprovalRequest.FormType.EXPENSE,
            status=ApprovalRequest.Status.APPROVED,
            doc_no="EX-002",
            applicant=self.staff,
            title="费用2",
            amount=Decimal("20"),
        )

        pi_ids = pickLatestPiIds([active_wh.id])
        self.assertEqual(pi_ids, [confirmed.id])
        self.assertEqual(sumPiAmount(pi_ids), Decimal("150.00"))

        with mock.patch(
            "apps.orders.workspace_summary.timezone.localdate",
            return_value=self.today,
        ):
            admin_data = buildWorkspaceSummary(
                base_qs=Order.objects.all(),
                user=self.admin,
                today=self.today,
            )
            staff_data = buildWorkspaceSummary(
                base_qs=Order.objects.all(),
                user=self.staff,
                today=self.today,
            )

        self.assertEqual(admin_data["overview"]["total_active"], 4)
        self.assertEqual(admin_data["overview"]["week_order_count"], 3)
        self.assertEqual(admin_data["overview"]["week_order_amount"], "150.00")
        self.assertEqual(admin_data["overview"]["purchase_complete_count"], 3)
        self.assertEqual(admin_data["materials"]["warehouse_complete"], 1)
        self.assertEqual(admin_data["materials"]["partial_count"], 1)
        self.assertEqual(admin_data["shipping"]["overdue"], 1)
        self.assertEqual(admin_data["production_qc"]["production_in_progress"], 1)
        self.assertEqual(admin_data["production_qc"]["production_complete"], 1)
        self.assertEqual(admin_data["production_qc"]["incoming_qc_done"], 1)
        self.assertEqual(admin_data["approvals"]["leave"], 1)
        self.assertEqual(admin_data["approvals"]["todo"], 1)
        self.assertEqual(admin_data["approvals"]["done"], 2)

        self.assertNotIn("week_order_amount", staff_data["overview"])
        self.assertNotIn("approvals", staff_data)

        self.client.force_authenticate(self.admin)
        with mock.patch("apps.orders.views.timezone.localdate", return_value=self.today):
            with mock.patch(
                "apps.orders.workspace_summary.timezone.localdate",
                return_value=self.today,
            ):
                res = self.client.get("/api/orders/workspace-summary/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["code"], "OK")
        self.assertEqual(res.data["data"]["overview"]["week_order_amount"], "150.00")

        self.client.force_authenticate(self.staff)
        with mock.patch("apps.orders.views.timezone.localdate", return_value=self.today):
            res_staff = self.client.get("/api/orders/workspace-summary/")
        self.assertEqual(res_staff.status_code, 200)
        self.assertNotIn("week_order_amount", res_staff.data["data"]["overview"])
        self.assertNotIn("approvals", res_staff.data["data"])

        self.client.force_authenticate(self.customer_user)
        res_cust = self.client.get("/api/orders/workspace-summary/")
        self.assertEqual(res_cust.status_code, 403)


class WorkspaceWeekAmountVisibilityTests(TestCase):
    """本周订单金额只有管理员和采购能看。"""

    def _overview(self, role):
        user = User.objects.create_user(username=f"amt_{role}", password="x", role=role)
        return buildWorkspaceSummary(base_qs=Order.objects.all(), user=user)["overview"]

    def test_admin_and_purchase_see_amount(self):
        for role in ("admin", "purchase"):
            self.assertIn("week_order_amount", self._overview(role), role)

    def test_others_do_not_see_amount(self):
        for role in ("warehouse", "production"):
            self.assertNotIn("week_order_amount", self._overview(role), role)


class WorkspaceDeliveryPerformanceTests(TestCase):
    """累计交期实绩：已完成的订单，按完成日对比交货日分提前/按期/延迟。"""

    def setUp(self):
        self.customer = Customer.objects.create(name="实绩客户")
        self.admin = User.objects.create_user(username="dp_admin", password="x", role="admin")
        self.today = date(2026, 12, 8)
        self.seq = 0

    def _order(self, stage, delivery, doneOn=None, orderType=None):
        self.seq += 1
        order = Order.objects.create(
            order_no=f"DP-{self.seq}",
            name="x",
            customer=self.customer,
            customer_seq=self.seq,
            delivery_date=delivery,
            start_date=self.today,
            current_stage=stage,
            created_by=self.admin,
            **({"order_type": orderType} if orderType else {}),
        )
        if doneOn:
            t = OrderStageTransition.objects.create(
                order=order,
                from_stage=Order.Stage.SHIPPING,
                to_stage=Order.Stage.DONE,
                kind=OrderStageTransition.Kind.ADVANCE,
                actor=self.admin,
            )
            OrderStageTransition.objects.filter(pk=t.pk).update(
                created_at=timezone.make_aware(datetime.combine(doneOn, datetime.min.time()))
            )
        return order

    def _performance(self, user=None):
        user = user or self.admin
        return buildWorkspaceSummary(base_qs=Order.objects.all(), user=user, today=self.today)[
            "delivery_performance"
        ]

    def test_counts_early_on_time_late_and_rate(self):
        d = date(2026, 12, 1)
        self._order(Order.Stage.DONE, d, doneOn=date(2026, 11, 29))  # 提前
        self._order(Order.Stage.DONE, d, doneOn=d)  # 按期
        self._order(Order.Stage.DONE, d, doneOn=date(2026, 12, 3))  # 延迟
        self._order(Order.Stage.DONE, d, doneOn=date(2026, 12, 2))  # 延迟
        self._order(Order.Stage.PRODUCTION, d)  # 未完成
        perf = self._performance()
        self.assertEqual(perf["total_orders"], 5)
        self.assertEqual(perf["completed"], 4)
        self.assertEqual((perf["early"], perf["on_time"], perf["late"]), (1, 1, 2))
        self.assertEqual(perf["achievement_rate"], 50.0)

    def test_rolled_back_order_is_not_counted_and_samples_are_excluded(self):
        d = date(2026, 12, 1)
        self._order(Order.Stage.SHIPPING, d, doneOn=d)  # 完成后又回档
        self._order(Order.Stage.DONE, d, doneOn=d, orderType=Order.OrderType.SAMPLE)
        perf = self._performance()
        self.assertEqual(perf["total_orders"], 1)
        self.assertEqual(perf["completed"], 0)
        self.assertIsNone(perf["achievement_rate"])

    def test_visible_to_every_internal_role(self):
        user = User.objects.create_user(username="dp_prod", password="x", role="production")
        self.assertIn("delivery_performance", buildWorkspaceSummary(base_qs=Order.objects.all(), user=user))


class WorkspaceAmountAnalysisTests(TestCase):
    """管理员经营分析：累计 / 本月 / 本周 + 近 6 个月，仅管理员和采购返回。"""

    def setUp(self):
        self.customer = Customer.objects.create(name="金额客户")
        self.admin = User.objects.create_user(username="aa_admin", password="x", role="admin")
        self.today = date(2026, 12, 9)  # 周三
        self.seq = 0

    def _order(self, createdOn, amount):
        self.seq += 1
        order = Order.objects.create(
            order_no=f"AA-{self.seq}",
            name="x",
            customer=self.customer,
            customer_seq=self.seq,
            delivery_date=self.today,
            start_date=createdOn,
            current_stage=Order.Stage.PURCHASE,
            created_by=self.admin,
        )
        Order.objects.filter(pk=order.pk).update(
            created_at=timezone.make_aware(datetime.combine(createdOn, datetime.min.time()))
        )
        pi = ProformaInvoice.objects.create(
            order=order, customer=self.customer, status=ProformaInvoice.Status.CONFIRMED
        )
        pi.items.create(line_no=1, quantity=Decimal("1"), unit_price=Decimal(amount))
        return order

    def _analysis(self, user):
        return buildWorkspaceSummary(base_qs=Order.objects.all(), user=user, today=self.today).get(
            "amount_analysis"
        )

    def test_totals_and_six_month_series(self):
        self._order(date(2026, 12, 8), "100")  # 本周 + 本月
        self._order(date(2026, 12, 1), "200")  # 本月（上周）
        self._order(date(2026, 11, 20), "300")
        self._order(date(2026, 7, 5), "400")  # 6 个月窗口之外，只计入累计
        self._order(date(2026, 8, 15), "50")
        data = self._analysis(self.admin)
        self.assertEqual(data["total"], "1050.00")
        self.assertEqual(data["month"], "300.00")
        self.assertEqual(data["week"], "100.00")
        self.assertEqual(
            data["months"],
            [
                {"month": "2026-07", "amount": "400.00"},
                {"month": "2026-08", "amount": "50.00"},
                {"month": "2026-09", "amount": "0.00"},
                {"month": "2026-10", "amount": "0.00"},
                {"month": "2026-11", "amount": "300.00"},
                {"month": "2026-12", "amount": "300.00"},
            ],
        )

    def test_samples_are_excluded(self):
        order = self._order(date(2026, 12, 8), "100")
        Order.objects.filter(pk=order.pk).update(order_type=Order.OrderType.SAMPLE)
        self.assertEqual(self._analysis(self.admin)["total"], "0.00")

    def test_only_admin_and_purchase_get_it(self):
        for role, expected in (("admin", True), ("purchase", True), ("warehouse", False), ("production", False)):
            user = User.objects.create_user(username=f"aa_role_{role}", password="x", role=role)
            self.assertEqual(self._analysis(user) is not None, expected, role)
