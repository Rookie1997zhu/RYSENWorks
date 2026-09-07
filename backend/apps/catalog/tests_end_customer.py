from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalog.models import Customer, EndCustomer
from apps.orders.models import Order

User = get_user_model()


class EndCustomerNestedTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="admin", password="pass123", role="admin")
        self.client.force_authenticate(user=self.admin)

    def test_create_customer_with_end_customers(self):
        res = self.client.post(
            "/api/customers/",
            {
                "name": "UNION",
                "address": "A1",
                "postal_code": "100000",
                "phone": "13800000001",
                "contact": "张三",
                "end_customers": [
                    {"name": "最终甲", "address": "B1", "postal_code": "200000", "phone": "13900000001"},
                    {"name": "最终乙", "address": "", "postal_code": "", "phone": ""},
                ],
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["code"], "OK")
        items = res.data["data"]["end_customers"]
        self.assertEqual(len(items), 2)
        names = {item["name"] for item in items}
        self.assertEqual(names, {"最终甲", "最终乙"})
        self.assertEqual(EndCustomer.objects.filter(customer__name="UNION").count(), 2)

    def test_update_diff_add_update_delete(self):
        customer = Customer.objects.create(name="ACME")
        keep = EndCustomer.objects.create(customer=customer, name="保留", phone="1")
        remove = EndCustomer.objects.create(customer=customer, name="删除", phone="2")

        res = self.client.patch(
            f"/api/customers/{customer.id}/",
            {
                "name": "ACME",
                "end_customers": [
                    {"id": keep.id, "name": "保留改", "address": "X", "postal_code": "", "phone": "11"},
                    {"name": "新建", "address": "", "postal_code": "", "phone": "33"},
                ],
            },
            format="json",
        )
        self.assertEqual(res.status_code, 200)
        keep.refresh_from_db()
        self.assertEqual(keep.name, "保留改")
        self.assertEqual(keep.phone, "11")
        self.assertFalse(EndCustomer.objects.filter(pk=remove.pk).exists())
        self.assertTrue(EndCustomer.objects.filter(customer=customer, name="新建").exists())
        self.assertEqual(customer.end_customers.count(), 2)

    def test_duplicate_end_customer_name_rejected(self):
        res = self.client.post(
            "/api/customers/",
            {
                "name": "DUPCO",
                "end_customers": [
                    {"name": "同名", "address": "", "postal_code": "", "phone": ""},
                    {"name": "同名", "address": "", "postal_code": "", "phone": ""},
                ],
            },
            format="json",
        )
        self.assertEqual(res.status_code, 400)

    def test_cannot_delete_end_customer_referenced_by_order(self):
        customer = Customer.objects.create(name="PROTECTED")
        end = EndCustomer.objects.create(customer=customer, name="被引用")
        Order.objects.create(
            order_no="EC-001",
            name="订单",
            customer=customer,
            end_customer=end,
            created_by=self.admin,
            delivery_date=timezone.localdate(),
        )
        res = self.client.patch(
            f"/api/customers/{customer.id}/",
            {"name": "PROTECTED", "end_customers": []},
            format="json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertEqual(EndCustomer.objects.filter(pk=end.pk).exists(), True)


class EndCustomerBilingualTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="admin_bi", password="pass123", role="admin")
        self.client.force_authenticate(user=self.admin)

    def test_create_with_bilingual_fields(self):
        res = self.client.post(
            "/api/customers/",
            {
                "name_en": "HELLOMISTERLEE",
                "name_ko": "헬로우리비스",
                "address_en": "Seoul EN",
                "address_ko": "서울 KO",
                "contact": "Guk Se Young",
                "phone": "+82 10 5788 8041",
                "end_customers": [
                    {
                        "name_en": "HELLO END",
                        "name_ko": "헬로최종",
                        "address_en": "Room 2004 EN",
                        "address_ko": "서울 강서구",
                        "contact": "Guk Se Young (국세영팀장님)",
                        "phone": "+82 10 5788 8041",
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.content)
        data = res.data["data"]
        self.assertEqual(data["name"], "HELLOMISTERLEE")
        self.assertEqual(data["address"], "Seoul EN")
        self.assertEqual(data["address_en"], "Seoul EN")
        self.assertEqual(data["address_ko"], "서울 KO")
        end = data["end_customers"][0]
        self.assertEqual(end["name"], "HELLO END")
        self.assertEqual(end["name_en"], "HELLO END")
        self.assertEqual(end["name_ko"], "헬로최종")
        self.assertEqual(end["address_en"], "Room 2004 EN")
        self.assertEqual(end["address_ko"], "서울 강서구")
        self.assertEqual(end["contact"], "Guk Se Young (국세영팀장님)")
        self.assertIn("HELLO END", end["display_name"])

    def test_legacy_name_address_still_accepted(self):
        res = self.client.post(
            "/api/customers/",
            {
                "name": "LEGACY CO",
                "address": "Legacy Addr",
                "end_customers": [
                    {"name": "Legacy End", "address": "End Addr", "phone": "1"},
                ],
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.content)
        data = res.data["data"]
        self.assertEqual(data["name_en"], "LEGACY CO")
        self.assertEqual(data["address_en"], "Legacy Addr")
        end = data["end_customers"][0]
        self.assertEqual(end["name_en"], "Legacy End")
        self.assertEqual(end["address_en"], "End Addr")


class OrderEndCustomerTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="admin2", password="pass123", role="admin")
        self.client.force_authenticate(user=self.admin)
        self.customer_a = Customer.objects.create(name="客户A")
        self.customer_b = Customer.objects.create(name="客户B")
        self.end_a = EndCustomer.objects.create(customer=self.customer_a, name="A最终")
        self.end_b = EndCustomer.objects.create(customer=self.customer_b, name="B最终")

    def test_create_order_with_end_customer_and_requirement(self):
        res = self.client.post(
            "/api/orders/",
            {
                "customer": self.customer_a.id,
                "order_no": "ORD-EC-1",
                "name": "带最终客户",
                "delivery_date": str(timezone.localdate()),
                "end_customer": self.end_a.id,
                "requirement": "加急",
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["code"], "OK")
        data = res.data["data"]
        self.assertEqual(data["end_customer"], self.end_a.id)
        self.assertEqual(data["end_customer_detail"]["name"], "A最终")
        self.assertEqual(data["requirement"], "加急")

    def test_reject_cross_customer_end_customer(self):
        res = self.client.post(
            "/api/orders/",
            {
                "customer": self.customer_a.id,
                "order_no": "ORD-EC-2",
                "name": "跨客户",
                "delivery_date": str(timezone.localdate()),
                "end_customer": self.end_b.id,
                "requirement": "",
            },
            format="json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("end_customer", res.data.get("errors", {}))

    def test_update_order_end_customer_and_requirement(self):
        order = Order.objects.create(
            order_no="ORD-EC-3",
            name="更新",
            customer=self.customer_a,
            created_by=self.admin,
            delivery_date=timezone.localdate(),
        )
        res = self.client.patch(
            f"/api/orders/{order.id}/",
            {
                "order_no": "ORD-EC-3",
                "name": "更新",
                "delivery_date": str(timezone.localdate()),
                "end_customer": self.end_a.id,
                "requirement": "新要求",
            },
            format="json",
        )
        self.assertEqual(res.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.end_customer_id, self.end_a.id)
        self.assertEqual(order.requirement, "新要求")


class CustomerRoleEndCustomerAccessTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.company_a = Customer.objects.create(name="绑定公司A", phone="111")
        self.company_b = Customer.objects.create(name="其它公司B", phone="222")
        EndCustomer.objects.create(customer=self.company_a, name="A最终1")
        EndCustomer.objects.create(customer=self.company_b, name="B最终1")
        self.customer_user = User.objects.create_user(
            username="cust_portal",
            password="pass123",
            role="customer",
            customer=self.company_a,
        )
        self.unbound_user = User.objects.create_user(
            username="cust_unbound",
            password="pass123",
            role="customer",
            customer=None,
        )
        self.purchase = User.objects.create_user(
            username="purchase_ec",
            password="pass123",
            role="purchase",
        )

    def test_customer_role_list_only_bound_company(self):
        self.client.force_authenticate(user=self.customer_user)
        res = self.client.get("/api/customers/")
        self.assertEqual(res.status_code, 200)
        items = res.data["data"]["items"] if "items" in res.data["data"] else res.data["data"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], self.company_a.id)
        self.assertEqual(items[0]["name"], "绑定公司A")
        names = {ec["name"] for ec in items[0]["end_customers"]}
        self.assertEqual(names, {"A最终1"})

    def test_customer_role_can_patch_end_customers(self):
        self.client.force_authenticate(user=self.customer_user)
        existing = EndCustomer.objects.get(customer=self.company_a, name="A最终1")
        res = self.client.patch(
            f"/api/customers/{self.company_a.id}/",
            {
                "name": "试图改名",
                "end_customers": [
                    {
                        "id": existing.id,
                        "name": "A最终1",
                        "address": "",
                        "postal_code": "",
                        "phone": "",
                    },
                    {"name": "新增最终", "address": "X", "postal_code": "", "phone": "99"},
                ],
            },
            format="json",
        )
        self.assertEqual(res.status_code, 200)
        self.company_a.refresh_from_db()
        self.assertEqual(self.company_a.name, "绑定公司A")
        self.assertEqual(self.company_a.end_customers.count(), 2)
        self.assertTrue(
            EndCustomer.objects.filter(customer=self.company_a, name="新增最终").exists()
        )

    def test_customer_role_cannot_create_or_delete_customer(self):
        self.client.force_authenticate(user=self.customer_user)
        create_res = self.client.post(
            "/api/customers/",
            {"name": "黑客公司", "end_customers": []},
            format="json",
        )
        self.assertEqual(create_res.status_code, 403)
        delete_res = self.client.delete(f"/api/customers/{self.company_a.id}/")
        self.assertEqual(delete_res.status_code, 403)

    def test_customer_role_cannot_patch_other_customer(self):
        self.client.force_authenticate(user=self.customer_user)
        res = self.client.patch(
            f"/api/customers/{self.company_b.id}/",
            {"end_customers": [{"name": "偷加", "address": "", "postal_code": "", "phone": ""}]},
            format="json",
        )
        self.assertEqual(res.status_code, 404)
        self.assertFalse(
            EndCustomer.objects.filter(customer=self.company_b, name="偷加").exists()
        )

    def test_unbound_customer_role_list_empty(self):
        self.client.force_authenticate(user=self.unbound_user)
        res = self.client.get("/api/customers/")
        self.assertEqual(res.status_code, 200)
        items = res.data["data"]["items"] if "items" in res.data["data"] else res.data["data"]
        self.assertEqual(len(items), 0)

    def test_purchase_cannot_patch_customer(self):
        self.client.force_authenticate(user=self.purchase)
        res = self.client.patch(
            f"/api/customers/{self.company_a.id}/",
            {"end_customers": [{"name": "采购乱改", "address": "", "postal_code": "", "phone": ""}]},
            format="json",
        )
        self.assertEqual(res.status_code, 403)
