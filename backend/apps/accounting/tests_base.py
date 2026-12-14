from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.orders.models import Order

User = get_user_model()


class AccountingTestCase(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="acc_admin", password="x", role="admin")
        self.staff = User.objects.create_user(username="acc_staff", password="x", role="purchase")
        self.customer = Customer.objects.create(name="ACME")
        self.buyer = User.objects.create_user(
            username="acc_buyer", password="x", role="customer", customer=self.customer
        )
        self.client = APIClient()
        self.client.force_authenticate(self.admin)

    def makeOrder(self, order_no, quantity=100, start_date=date(2026, 3, 10), **kw):
        kw.setdefault("customer", self.customer)
        kw.setdefault("delivery_date", date(2027, 1, 1))
        return Order.objects.create(
            order_no=order_no,
            quantity=quantity,
            start_date=start_date,
            created_by=self.admin,
            **kw,
        )
