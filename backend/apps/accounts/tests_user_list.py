from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

User = get_user_model()


class UserListQueryTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="admin", password="pass123", role="admin")
        self.u1 = User.objects.create_user(
            username="alice", password="pass123", role="purchase", first_name="Alice"
        )
        self.u2 = User.objects.create_user(
            username="bob", password="pass123", role="warehouse", first_name="Bob"
        )
        self.client.force_authenticate(user=self.admin)

    def test_list_is_paginated(self):
        res = self.client.get("/api/users/", {"page_size": 1})
        self.assertEqual(res.status_code, 200)
        data = res.data["data"]
        self.assertIn("items", data)
        self.assertIn("pagination", data)
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["pagination"]["count"], 3)
        self.assertEqual(data["pagination"]["page_size"], 1)

    def test_search_by_username(self):
        res = self.client.get("/api/users/", {"search": "alice"})
        self.assertEqual(res.status_code, 200)
        usernames = [item["username"] for item in res.data["data"]["items"]]
        self.assertEqual(usernames, ["alice"])

    def test_search_by_first_name(self):
        res = self.client.get("/api/users/", {"search": "Bob"})
        self.assertEqual(res.status_code, 200)
        usernames = [item["username"] for item in res.data["data"]["items"]]
        self.assertEqual(usernames, ["bob"])

    def test_non_admin_forbidden(self):
        self.client.force_authenticate(user=self.u1)
        res = self.client.get("/api/users/")
        self.assertEqual(res.status_code, 403)
