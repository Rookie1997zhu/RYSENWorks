"""Role functional permission matrix: defaults match legacy hard-coded access."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import RolePermission
from apps.audit.models import AuditLog
from apps.common.permission_registry import (
    clearRolePermissionCache,
    roleHasPermission,
    rolePermissionCodes,
)

User = get_user_model()


class RolePermissionDefaultsTests(TestCase):
    def setUp(self):
        clearRolePermissionCache()
        self.admin = User.objects.create_user(username="rp_admin", password="x", role="admin")
        self.purchase = User.objects.create_user(username="rp_purchase", password="x", role="purchase")
        self.warehouse = User.objects.create_user(username="rp_warehouse", password="x", role="warehouse")
        self.production = User.objects.create_user(username="rp_production", password="x", role="production")
        self.customer = User.objects.create_user(username="rp_customer", password="x", role="customer")
        self.client = APIClient()

    def _login(self, user):
        self.client.force_authenticate(user=user)

    def test_default_codes_match_legacy(self):
        self.assertTrue(roleHasPermission("admin", "order.edit"))
        self.assertTrue(roleHasPermission("purchase", "order.create"))
        self.assertFalse(roleHasPermission("purchase", "order.edit"))
        self.assertFalse(roleHasPermission("purchase", "order.delete"))
        self.assertTrue(roleHasPermission("purchase", "order.meta_edit"))
        self.assertFalse(roleHasPermission("purchase", "attachment.review"))
        self.assertTrue(roleHasPermission("purchase", "pi.view"))
        self.assertFalse(roleHasPermission("purchase", "pi.create"))
        self.assertTrue(roleHasPermission("purchase", "bom.create"))
        self.assertFalse(roleHasPermission("warehouse", "bom.create"))
        self.assertTrue(roleHasPermission("warehouse", "shipment.create"))
        self.assertFalse(roleHasPermission("purchase", "shipment.create"))
        self.assertTrue(roleHasPermission("warehouse", "inventory.edit"))
        self.assertFalse(roleHasPermission("purchase", "inventory.edit"))
        self.assertFalse(roleHasPermission("purchase", "customer.view"))
        self.assertFalse(roleHasPermission("purchase", "holiday.manage"))
        self.assertEqual(rolePermissionCodes("customer"), [])

    def test_me_returns_permissions(self):
        self._login(self.purchase)
        res = self.client.get("/api/auth/me/")
        self.assertEqual(res.status_code, 200)
        codes = res.data["data"]["permissions"]
        self.assertIn("order.create", codes)
        self.assertNotIn("order.edit", codes)
        self.assertIn("bom.edit", codes)

    def test_default_api_access_matrix(self):
        # purchase: create order ok, edit order forbidden, bom create ok, pi create forbidden
        self._login(self.purchase)
        self.assertEqual(self.client.post("/api/orders/", {"order_no": "RP-1"}, format="json").status_code, 400)
        # 400 validation means permission passed; craft minimal valid isn't needed — use OPTIONS or check 403 vs not
        # Instead hit PI create on missing order → 404 after permission, or use a known endpoint.
        # Use holidays sync as holiday.manage and inventory adjust.
        self.assertEqual(self.client.post("/api/holidays/sync/", {"year": 2026}, format="json").status_code, 403)
        self.assertEqual(self.client.post("/api/inventory/items/adjust/", {}, format="json").status_code, 403)

        self._login(self.warehouse)
        # freight rates list is still IsNotCustomerRole — inventory adjust should pass permission then fail validation
        res = self.client.post("/api/inventory/items/adjust/", {}, format="json")
        self.assertIn(res.status_code, (400, 404))
        self.assertNotEqual(res.status_code, 403)

        self._login(self.production)
        self.assertEqual(self.client.post("/api/inventory/items/adjust/", {}, format="json").status_code, 403)

    def test_override_takes_effect_immediately(self):
        self.assertFalse(roleHasPermission("warehouse", "bom.edit"))
        RolePermission.objects.create(role="warehouse", code="bom.view", allowed=True)
        RolePermission.objects.create(role="warehouse", code="bom.edit", allowed=True)
        clearRolePermissionCache("warehouse")
        self.assertTrue(roleHasPermission("warehouse", "bom.edit"))

        self._login(self.warehouse)
        # listing boms for missing order → 404 after view permission
        res = self.client.get("/api/orders/999999/boms/")
        self.assertEqual(res.status_code, 404)

        RolePermission.objects.filter(role="warehouse", code="bom.view").update(allowed=False)
        clearRolePermissionCache("warehouse")
        res = self.client.get("/api/orders/999999/boms/")
        self.assertEqual(res.status_code, 403)

    def test_console_matrix_get_put_and_audit(self):
        self._login(self.purchase)
        self.assertEqual(self.client.get("/api/console/role-permissions/").status_code, 403)

        self._login(self.admin)
        res = self.client.get("/api/console/role-permissions/")
        self.assertEqual(res.status_code, 200)
        payload = res.data["data"]
        self.assertEqual([r["role"] for r in payload["roles"]], ["purchase", "warehouse", "production"])

        items = []
        for role_block in payload["roles"]:
            for cell in role_block["cells"]:
                allowed = cell["allowed"]
                if role_block["role"] == "warehouse" and cell["code"] == "bom.edit":
                    allowed = True
                if role_block["role"] == "warehouse" and cell["code"] == "bom.view":
                    allowed = True
                items.append({"role": role_block["role"], "code": cell["code"], "allowed": allowed})

        res = self.client.put("/api/console/role-permissions/", {"items": items}, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertTrue(roleHasPermission("warehouse", "bom.edit"))
        self.assertTrue(
            AuditLog.objects.filter(target_type="role_permission", actor=self.admin).exists()
        )

    def test_locked_and_depends_validation(self):
        self._login(self.admin)
        # try to unlock order.view off
        res = self.client.put(
            "/api/console/role-permissions/",
            {"items": [{"role": "purchase", "code": "order.view", "allowed": False}]},
            format="json",
        )
        self.assertEqual(res.status_code, 400)

        res = self.client.put(
            "/api/console/role-permissions/",
            {"items": [{"role": "warehouse", "code": "bom.edit", "allowed": True}]},
            format="json",
        )
        # bom.view default True so depends ok; warehouse bom.view defaults True
        self.assertEqual(res.status_code, 200, res.data)

        # cancel view while edit still on
        RolePermission.objects.update_or_create(
            role="warehouse", code="bom.edit", defaults={"allowed": True}
        )
        clearRolePermissionCache("warehouse")
        res = self.client.put(
            "/api/console/role-permissions/",
            {
                "items": [
                    {"role": "warehouse", "code": "bom.view", "allowed": False},
                    {"role": "warehouse", "code": "bom.edit", "allowed": True},
                ]
            },
            format="json",
        )
        self.assertEqual(res.status_code, 400)
