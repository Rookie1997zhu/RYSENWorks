from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.orders.models import Order

User = get_user_model()


class ScheduleCustomerNameTests(TestCase):
    def test_schedule_rows_include_customer_name(self):
        admin = User.objects.create_user(username="sched_admin", password="x", role="admin")
        customer = Customer.objects.create(name="Busan Marine Parts")
        Order.objects.create(
            order_no="SCHED-001",
            customer=customer,
            delivery_date=date(2026, 12, 18),
            created_by=admin,
        )
        client = APIClient()
        client.force_authenticate(admin)

        response = client.get("/api/orders/schedule/", {"from": "2026-12-01", "to": "2026-12-31"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"][0]["customer_name"], "Busan Marine Parts")
