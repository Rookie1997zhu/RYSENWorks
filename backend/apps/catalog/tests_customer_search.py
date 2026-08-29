from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.catalog.models import Customer

User = get_user_model()


class CustomerSearchTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="admin", password="pass123", role="admin")
        self.purchase = User.objects.create_user(
            username="purchase", password="pass123", role="purchase"
        )
        self.c1 = Customer.objects.create(name="UNION", contact="张三", phone="13800000001")
        self.c2 = Customer.objects.create(name="ACME", contact="李四", phone="13900000002")

    def test_search_by_name(self):
        self.client.force_authenticate(user=self.purchase)
        res = self.client.get("/api/customers/", {"search": "UNION"})
        self.assertEqual(res.status_code, 200)
        ids = [item["id"] for item in res.data["data"]["items"]]
        self.assertEqual(ids, [self.c1.id])

    def test_search_by_phone(self):
        self.client.force_authenticate(user=self.purchase)
        res = self.client.get("/api/customers/", {"search": "139000"})
        self.assertEqual(res.status_code, 200)
        ids = [item["id"] for item in res.data["data"]["items"]]
        self.assertEqual(ids, [self.c2.id])

    def test_no_search_returns_all(self):
        self.client.force_authenticate(user=self.purchase)
        res = self.client.get("/api/customers/")
        self.assertEqual(res.status_code, 200)
        ids = {item["id"] for item in res.data["data"]["items"]}
        self.assertEqual(ids, {self.c1.id, self.c2.id})

    def test_non_admin_cannot_create(self):
        self.client.force_authenticate(user=self.purchase)
        res = self.client.post("/api/customers/", {"name": "NEWCO"}, format="json")
        self.assertEqual(res.status_code, 403)

    def test_admin_can_create(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.post("/api/customers/", {"name": "NEWCO"}, format="json")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["code"], "OK")
        self.assertEqual(res.data["data"]["name"], "NEWCO")
