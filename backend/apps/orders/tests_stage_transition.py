from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.orders.models import OrderStageTransition

User = get_user_model()


class StageTransitionWriteTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="tr-admin", password="pass", role="admin")
        self.customer = Customer.objects.create(name="Transition Co")
        self.client.force_authenticate(self.admin)

    def test_create_advance_and_rollback_each_write_one_row(self):
        created = self.client.post(
            "/api/orders/",
            {
                "customer": self.customer.id,
                "order_no": "TR-1",
                "name": "记录",
                "delivery_date": (timezone.localdate() + timedelta(days=7)).isoformat(),
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        order_id = created.data["data"]["id"]
        self.assertEqual(
            list(OrderStageTransition.objects.filter(order_id=order_id).values_list("kind", "to_stage")),
            [("create", "order")],
        )
        advanced = self.client.post(f"/api/orders/{order_id}/advance/")
        self.assertEqual(advanced.status_code, 200, advanced.data)
        rolled = self.client.post(f"/api/orders/{order_id}/rollback/")
        self.assertEqual(rolled.status_code, 200, rolled.data)
        kinds = list(
            OrderStageTransition.objects.filter(order_id=order_id).order_by("id").values_list("kind", "from_stage", "to_stage")
        )
        self.assertEqual(
            kinds,
            [
                ("create", "", "order"),
                ("advance", "order", "purchase"),
                ("rollback", "purchase", "order"),
            ],
        )
