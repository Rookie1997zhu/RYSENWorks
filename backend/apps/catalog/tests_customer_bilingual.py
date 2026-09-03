from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.catalog.models import Customer

User = get_user_model()


class CustomerBilingualNameTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="admin", password="pass123", role="admin")
        self.client.force_authenticate(user=self.admin)

    def test_create_with_ko_and_en(self):
        res = self.client.post(
            "/api/customers/",
            {"name_ko": "유니온", "name_en": "UNION", "end_customers": []},
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        data = res.data["data"]
        self.assertEqual(data["name"], "UNION")
        self.assertEqual(data["name_ko"], "유니온")
        self.assertEqual(data["name_en"], "UNION")
        self.assertEqual(data["display_name"], "UNION / 유니온")

    def test_create_ko_only(self):
        res = self.client.post(
            "/api/customers/",
            {"name_ko": "한글만", "name_en": "", "end_customers": []},
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["data"]["name"], "한글만")

    def test_reject_empty_bilingual(self):
        res = self.client.post(
            "/api/customers/",
            {"name_ko": "", "name_en": "", "end_customers": []},
            format="json",
        )
        self.assertEqual(res.status_code, 400)

    def test_legacy_name_still_works(self):
        res = self.client.post(
            "/api/customers/",
            {"name": "LEGACYCO", "end_customers": []},
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["data"]["name"], "LEGACYCO")
        self.assertEqual(res.data["data"]["name_en"], "LEGACYCO")

    def test_search_by_name_ko(self):
        Customer.objects.create(name="SEARCHME", name_en="SEARCHME", name_ko="검색고객")
        res = self.client.get("/api/customers/", {"search": "검색"})
        self.assertEqual(res.status_code, 200)
        names = [c["name"] for c in res.data["data"]["items"]]
        self.assertIn("SEARCHME", names)
