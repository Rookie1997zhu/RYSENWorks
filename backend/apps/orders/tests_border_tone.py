from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.catalog.models import Customer
from apps.orders.attention import borderTone
from apps.orders.models import Order, OrderStageTransition



class OrderBorderToneTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.admin = User.objects.create_user(username="border-admin", password="pass", role="admin")
        self.customer = Customer.objects.create(name="边框客户")
        self.client = APIClient()
        self.client.force_authenticate(self.admin)

    def _order(self, **kwargs):
        defaults = {
            "order_no": f"RY-B-{Order.objects.count() + 1}",
            "name": "边框单",
            "customer": self.customer,
            "delivery_date": self.today + timedelta(days=10),
            "current_stage": Order.Stage.ORDER,
            "created_by": self.admin,
            "had_delivery_overdue": False,
        }
        defaults.update(kwargs)
        return Order.objects.create(**defaults)

    def test_border_tone_priority(self):
        overdue = self._order(delivery_date=self.today - timedelta(days=1))
        self.assertEqual(
            borderTone(
                delivery_date=overdue.delivery_date,
                today=self.today,
                current_stage=overdue.current_stage,
                had_delivery_overdue=False,
            ),
            "overdue",
        )
        sticky = self._order(
            delivery_date=self.today + timedelta(days=20),
            current_stage=Order.Stage.PRODUCTION,
            had_delivery_overdue=True,
        )
        self.assertEqual(
            borderTone(
                delivery_date=sticky.delivery_date,
                today=self.today,
                current_stage=sticky.current_stage,
                had_delivery_overdue=True,
            ),
            "overdue",
        )
        soon = self._order(delivery_date=self.today + timedelta(days=3))
        self.assertEqual(
            borderTone(
                delivery_date=soon.delivery_date,
                today=self.today,
                current_stage=soon.current_stage,
                had_delivery_overdue=False,
            ),
            "due_soon",
        )
        early = self._order(
            delivery_date=self.today + timedelta(days=10),
            current_stage=Order.Stage.SHIPPING,
        )
        self.assertEqual(
            borderTone(
                delivery_date=early.delivery_date,
                today=self.today,
                current_stage=early.current_stage,
                had_delivery_overdue=False,
                shipping_entered_date=self.today - timedelta(days=1),
            ),
            "early_ship",
        )

    def test_list_marks_overdue_and_sorts_by_customer(self):
        other = Customer.objects.create(name="另一客户")
        late = self._order(
            order_no="RY-B-LATE",
            delivery_date=self.today - timedelta(days=2),
            customer=other,
        )
        early_ship = self._order(
            order_no="RY-B-EARLY",
            delivery_date=self.today + timedelta(days=15),
            current_stage=Order.Stage.SHIPPING,
            customer=self.customer,
        )
        OrderStageTransition.objects.create(
            order=early_ship,
            from_stage=Order.Stage.PRODUCTION,
            to_stage=Order.Stage.SHIPPING,
            kind=OrderStageTransition.Kind.ADVANCE,
            actor=self.admin,
        )
        # backdate transition
        OrderStageTransition.objects.filter(order=early_ship).update(
            created_at=timezone.now() - timedelta(days=5)
        )

        response = self.client.get(
            "/api/orders/",
            {"stage": "active", "ordering": "customer,delivery_date", "page_size": 50},
        )
        self.assertEqual(response.status_code, 200, response.data)
        items = response.data["data"]["items"]
        by_no = {item["order_no"]: item for item in items}
        self.assertTrue(by_no["RY-B-LATE"]["had_delivery_overdue"])
        self.assertEqual(by_no["RY-B-LATE"]["border_tone"], "overdue")
        self.assertEqual(by_no["RY-B-EARLY"]["border_tone"], "early_ship")
        late.refresh_from_db()
        self.assertTrue(late.had_delivery_overdue)

        # customer_id ascending: self.customer then other
        nos = [item["order_no"] for item in items if item["order_no"].startswith("RY-B-")]
        self.assertLess(nos.index("RY-B-EARLY"), nos.index("RY-B-LATE"))
