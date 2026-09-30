from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.audit.models import AuditLog
from apps.catalog.models import Customer
from apps.orders.models import OrderDeliveryChange

User = get_user_model()


class DeliveryChangeTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="dc-admin", password="pass", role="admin")
        self.staff = User.objects.create_user(username="dc-purchase", password="pass", role="purchase")
        self.customer_org = Customer.objects.create(name="Delivery Co")
        self.customer_user = User.objects.create_user(
            username="dc-customer",
            password="pass",
            role="customer",
            customer=self.customer_org,
        )
        self.client.force_authenticate(self.admin)
        self.original = timezone.localdate() + timedelta(days=5)
        created = self.client.post(
            "/api/orders/",
            {
                "customer": self.customer_org.id,
                "order_no": "DC-1",
                "name": "交期单",
                "delivery_date": self.original.isoformat(),
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.order_id = created.data["data"]["id"]

    def _patch(self, payload, client=None):
        http = client or self.client
        return http.patch(f"/api/orders/{self.order_id}/", payload, format="json")

    def test_missing_reason_does_not_change_date(self):
        later = (self.original + timedelta(days=3)).isoformat()
        res = self._patch({"delivery_date": later})
        self.assertEqual(res.status_code, 400, res.data)
        self.assertEqual(res.data["code"], "ORDER_DELIVERY_REASON_REQUIRED")
        blank = self._patch({"delivery_date": later, "delivery_change_reason": "  "})
        self.assertEqual(blank.status_code, 400, blank.data)
        self.assertEqual(blank.data["code"], "ORDER_DELIVERY_REASON_REQUIRED")
        self.assertEqual(OrderDeliveryChange.objects.filter(order_id=self.order_id).count(), 0)
        detail = self.client.get(f"/api/orders/{self.order_id}/")
        self.assertEqual(detail.data["data"]["delivery_date"], self.original.isoformat())

    def test_change_writes_history_and_audit_newest_first(self):
        first = (self.original + timedelta(days=3)).isoformat()
        second = (self.original + timedelta(days=6)).isoformat()
        moved = self._patch({"delivery_date": first, "delivery_change_reason": "客户要求延期"})
        self.assertEqual(moved.status_code, 200, moved.data)
        self.assertEqual(moved.data["data"]["delivery_date"], first)
        again = self._patch({"delivery_date": second, "delivery_change_reason": "再延三天"})
        self.assertEqual(again.status_code, 200, again.data)
        history = again.data["data"]["delivery_changes"]
        self.assertEqual(
            [(row["from_date"], row["to_date"], row["reason"]) for row in history],
            [
                (first, second, "再延三天"),
                (self.original.isoformat(), first, "客户要求延期"),
            ],
        )
        self.assertEqual(history[0]["actor_name"], "dc-admin")
        log = (
            AuditLog.objects.filter(target_type="order", target_id=str(self.order_id), action=AuditLog.Action.UPDATE)
            .order_by("-id")
            .first()
        )
        self.assertIsNotNone(log)
        self.assertEqual(log.changes["delivery_change_reason"], ["", "再延三天"])
        self.assertEqual(log.changes["delivery_date"][1], second)

    def test_unchanged_date_or_other_fields_do_not_write_a_row(self):
        renamed = self._patch({"name": "只改名称"})
        self.assertEqual(renamed.status_code, 200, renamed.data)
        same = self._patch({"delivery_date": self.original.isoformat()})
        self.assertEqual(same.status_code, 200, same.data)
        self.assertEqual(OrderDeliveryChange.objects.filter(order_id=self.order_id).count(), 0)
        self.assertEqual(same.data["data"]["delivery_changes"], [])

    def test_date_before_start_is_rejected(self):
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        res = self._patch({"delivery_date": yesterday, "delivery_change_reason": "提前"})
        self.assertEqual(res.status_code, 400, res.data)
        self.assertEqual(res.data["code"], "VALIDATION_ERROR")
        self.assertEqual(OrderDeliveryChange.objects.filter(order_id=self.order_id).count(), 0)

    def test_milestone_date_is_not_a_delivery_change(self):
        sample = (self.original + timedelta(days=1)).isoformat()
        created = self.client.post(
            f"/api/orders/{self.order_id}/milestones/",
            {"kind": "confirm_sample", "date": sample, "title": "确认样"},
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(OrderDeliveryChange.objects.filter(order_id=self.order_id).count(), 0)

    def test_staff_without_edit_permission_is_forbidden(self):
        later = (self.original + timedelta(days=1)).isoformat()
        staff = APIClient()
        staff.force_authenticate(self.staff)
        res = self._patch(
            {"delivery_date": later, "delivery_change_reason": "无权"},
            client=staff,
        )
        self.assertEqual(res.status_code, 403, res.data)

    def test_anonymous_is_unauthorized(self):
        res = APIClient().patch(
            f"/api/orders/{self.order_id}/",
            {"name": "x"},
            format="json",
        )
        self.assertEqual(res.status_code, 401, res.data)

    def test_list_omits_history_and_customer_detail_hides_it(self):
        later = (self.original + timedelta(days=2)).isoformat()
        moved = self._patch({"delivery_date": later, "delivery_change_reason": "客户要求延期"})
        self.assertEqual(moved.status_code, 200, moved.data)
        listed = self.client.get("/api/orders/")
        self.assertEqual(listed.status_code, 200, listed.data)
        row = next(item for item in listed.data["data"]["items"] if item["id"] == self.order_id)
        self.assertNotIn("delivery_changes", row)

        customer = APIClient()
        customer.force_authenticate(self.customer_user)
        hidden = customer.get(f"/api/orders/{self.order_id}/")
        self.assertEqual(hidden.status_code, 200, hidden.data)
        self.assertNotIn("delivery_changes", hidden.data["data"])

        visible = self.client.get(f"/api/orders/{self.order_id}/")
        self.assertEqual(visible.data["data"]["delivery_changes"][0]["reason"], "客户要求延期")
        self.assertEqual(visible.data["data"]["delivery_changes"][0]["from_date"], self.original.isoformat())
        self.assertEqual(visible.data["data"]["delivery_changes"][0]["to_date"], later)
