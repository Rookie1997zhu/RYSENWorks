from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.orders.models import Order, OrderMilestone

User = get_user_model()


class OrderMilestoneApiTests(TestCase):
    def setUp(self):
        self.customer = Customer.objects.create(name="Milestone C1")
        self.admin = User.objects.create_user(username="ms_admin", password="pass", role="admin")
        self.customer_user = User.objects.create_user(
            username="ms_cust1",
            password="pass",
            role="customer",
            customer=self.customer,
        )
        other_customer = Customer.objects.create(name="Milestone C2")
        self.other_customer_user = User.objects.create_user(
            username="ms_cust2",
            password="pass",
            role="customer",
            customer=other_customer,
        )
        self.order = Order.objects.create(
            order_no="99-001",
            customer=self.customer,
            customer_seq=1,
            delivery_date=date.today() + timedelta(days=30),
            start_date=date.today(),
            created_by=self.admin,
        )
        self.client = APIClient()

    def test_create_list_and_mark_done(self):
        self.client.force_authenticate(self.admin)
        res = self.client.post(
            f"/api/orders/{self.order.id}/milestones/",
            {
                "kind": "confirm_sample",
                "date": str(date.today() + timedelta(days=7)),
                "title": "首样",
                "quantity": 3,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        mid = res.data["data"]["id"]

        listed = self.client.get(f"/api/orders/{self.order.id}/milestones/")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.data["data"]), 1)

        patched = self.client.patch(
            f"/api/orders/{self.order.id}/milestones/{mid}/",
            {"is_done": True},
            format="json",
        )
        self.assertEqual(patched.status_code, 200, patched.data)
        self.assertTrue(patched.data["data"]["is_done"])
        self.assertEqual(patched.data["data"]["done_at"], str(date.today()))

    def test_other_kind_requires_title(self):
        self.client.force_authenticate(self.admin)
        res = self.client.post(
            f"/api/orders/{self.order.id}/milestones/",
            {"kind": "other", "date": str(date.today())},
            format="json",
        )
        self.assertEqual(res.status_code, 400)

    def test_customer_read_own_write_forbidden(self):
        OrderMilestone.objects.create(
            order=self.order,
            kind=OrderMilestone.Kind.CHECKPOINT,
            date=date.today(),
            title="节点",
            created_by=self.admin,
        )
        self.client.force_authenticate(self.customer_user)
        listed = self.client.get(f"/api/orders/{self.order.id}/milestones/")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.data["data"]), 1)

        created = self.client.post(
            f"/api/orders/{self.order.id}/milestones/",
            {"kind": "confirm_sample", "date": str(date.today())},
            format="json",
        )
        self.assertEqual(created.status_code, 403)
        self.assertEqual(created.data["code"], "AUTH_FORBIDDEN")

    def test_customer_other_order_get_404(self):
        self.client.force_authenticate(self.other_customer_user)
        res = self.client.get(f"/api/orders/{self.order.id}/milestones/")
        self.assertEqual(res.status_code, 404)

    def test_schedule_includes_milestones_in_range(self):
        in_range = date.today() + timedelta(days=3)
        out_range = date.today() + timedelta(days=60)
        OrderMilestone.objects.create(
            order=self.order,
            kind=OrderMilestone.Kind.BULK_SAMPLE,
            date=in_range,
            title="在区间",
            created_by=self.admin,
        )
        OrderMilestone.objects.create(
            order=self.order,
            kind=OrderMilestone.Kind.CHECKPOINT,
            date=out_range,
            title="区间外",
            created_by=self.admin,
        )
        lonely = Order.objects.create(
            order_no="99-002",
            customer=self.customer,
            customer_seq=2,
            delivery_date=date.today() + timedelta(days=90),
            start_date=date.today() + timedelta(days=80),
            created_by=self.admin,
        )
        OrderMilestone.objects.create(
            order=lonely,
            kind=OrderMilestone.Kind.CONFIRM_SAMPLE,
            date=in_range,
            title="孤立节点",
            created_by=self.admin,
        )

        self.client.force_authenticate(self.admin)
        frm = date.today()
        to = date.today() + timedelta(days=10)
        res = self.client.get("/api/orders/schedule/", {"from": str(frm), "to": str(to)})
        self.assertEqual(res.status_code, 200, res.data)
        rows = {row["id"]: row for row in res.data["data"]}
        self.assertIn(self.order.id, rows)
        self.assertIn(lonely.id, rows)
        self.assertEqual(len(rows[self.order.id]["milestones"]), 1)
        self.assertEqual(rows[self.order.id]["milestones"][0]["title"], "在区间")
        self.assertEqual(len(rows[lonely.id]["milestones"]), 1)
