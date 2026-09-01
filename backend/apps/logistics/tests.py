from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalog.models import Customer, Product
from apps.logistics.freight import calcAirFreight
from apps.logistics.models import FreightRate, Shipment, ShipmentItem
from apps.orders.models import Order

User = get_user_model()


class CalcAirFreightTests(TestCase):
    def setUp(self):
        FreightRate.objects.create(
            transport_mode="air",
            payment_type="collect",
            weight_from=Decimal("0"),
            weight_to=Decimal("1"),
            amount=Decimal("21000"),
            currency="KRW",
        )
        FreightRate.objects.create(
            transport_mode="air",
            payment_type="prepaid",
            weight_from=Decimal("0"),
            weight_to=Decimal("1"),
            amount=Decimal("95"),
            currency="CNY",
        )
        FreightRate.objects.create(
            transport_mode="air",
            payment_type="collect",
            weight_from=Decimal("1.1"),
            weight_to=Decimal("1.5"),
            amount=Decimal("26000"),
            currency="KRW",
        )
        FreightRate.objects.create(
            transport_mode="air",
            payment_type="prepaid",
            weight_from=Decimal("1.1"),
            weight_to=Decimal("1.5"),
            amount=Decimal("117.5"),
            currency="CNY",
        )
        FreightRate.objects.create(
            transport_mode="air",
            payment_type="collect",
            weight_from=Decimal("49.6"),
            weight_to=Decimal("50"),
            amount=Decimal("462000"),
            currency="KRW",
        )

    def test_prepaid_first_tier_is_95_not_21000(self):
        result = calcAirFreight(0.4, 22, 17, 9, 1, "prepaid")
        self.assertEqual(result["freight_amount"], Decimal("95"))
        self.assertEqual(result["freight_currency"], "CNY")

    def test_collect_first_tier_21000(self):
        result = calcAirFreight(0.4, 10, 10, 10, 1, "collect")
        self.assertEqual(result["freight_amount"], Decimal("21000"))
        self.assertEqual(result["freight_currency"], "KRW")

    def test_uses_volume_weight_when_larger(self):
        # 22*17*9/6000 = 0.561 -> still tier 1
        result = calcAirFreight(0.1, 22, 17, 9, 1, "collect")
        self.assertEqual(result["freight_basis"], "volume")
        self.assertEqual(result["volume_weight"], Decimal("0.56"))

    def test_over_50kg_raises(self):
        with self.assertRaises(ValidationError):
            calcAirFreight(51, 10, 10, 10, 1, "collect")

    def test_gap_weight_uses_next_tier(self):
        # 1.05 falls between 1 and 1.1 -> next tier weight_to=1.5
        result = calcAirFreight(Decimal("1.05"), 1, 1, 1, 1, "prepaid")
        self.assertEqual(result["freight_amount"], Decimal("117.5"))


class ShipmentApiTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="ship_admin", password="pass12345", role="admin"
        )
        self.warehouse = User.objects.create_user(
            username="ship_wh", password="pass12345", role="warehouse"
        )
        self.customer_user = User.objects.create_user(
            username="ship_cust", password="pass12345", role="customer"
        )
        self.customer = Customer.objects.create(name="API Cust")
        self.product = Product.objects.create(code="P1", name="Prod")
        self.order = Order.objects.create(
            order_no="RY-TEST-001",
            name="Test Order",
            customer=self.customer,
            product=self.product,
            quantity=10,
            delivery_date=timezone.localdate(),
            created_by=self.admin,
            current_stage=Order.Stage.SHIPPING,
        )
        FreightRate.objects.create(
            transport_mode="air",
            payment_type="collect",
            weight_from=0,
            weight_to=1,
            amount=21000,
            currency="KRW",
        )
        FreightRate.objects.create(
            transport_mode="air",
            payment_type="prepaid",
            weight_from=0,
            weight_to=1,
            amount=95,
            currency="CNY",
        )
        self.client = APIClient()

    def test_create_shipment_and_calculate(self):
        self.client.force_authenticate(self.warehouse)
        resp = self.client.post(
            f"/api/orders/{self.order.id}/shipments/",
            {
                "transport_mode": "air",
                "payment_type": "collect",
                "consignee_name": "API Cust",
                "items": [
                    {
                        "description": "SAMPLE",
                        "quantity": 30,
                        "qty_per_carton": 30,
                        "gross_per_carton": "0.4",
                        "length_cm": 22,
                        "width_cm": 17,
                        "height_cm": 9,
                        "unit_price": "3",
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 201, resp.content)
        shipment_id = resp.json()["data"]["id"]
        item = resp.json()["data"]["items"][0]
        self.assertEqual(Decimal(item["cartons"]), Decimal("1.00"))
        self.assertEqual(Decimal(item["amount"]), Decimal("90.00"))

        calc = self.client.post(
            f"/api/logistics/shipments/{shipment_id}/calculate-freight/",
            {
                "actual_weight": "0.4",
                "length_cm": 22,
                "width_cm": 17,
                "height_cm": 9,
                "cartons": 1,
                "payment_type": "prepaid",
                "persist": True,
            },
            format="json",
        )
        self.assertEqual(calc.status_code, 200, calc.content)
        self.assertEqual(
            Decimal(calc.json()["data"]["selected"]["freight_amount"]),
            Decimal("95.00"),
        )
        shipment = Shipment.objects.get(pk=shipment_id)
        self.assertEqual(shipment.freight_amount, Decimal("95.00"))

    def test_customer_cannot_list(self):
        self.client.force_authenticate(self.customer_user)
        resp = self.client.get(f"/api/orders/{self.order.id}/shipments/")
        self.assertEqual(resp.status_code, 403)


class DocumentBuilderTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="doc_admin", password="pass12345", role="admin"
        )
        self.customer = Customer.objects.create(name="DOC Cust")
        self.product = Product.objects.create(code="D1", name="DocProd")
        self.order = Order.objects.create(
            order_no="RY-DOC-001",
            name="Doc Order",
            customer=self.customer,
            product=self.product,
            quantity=10,
            delivery_date=timezone.localdate(),
            created_by=self.admin,
            current_stage=Order.Stage.SHIPPING,
        )

    def test_render_air_workbooks(self):
        from apps.logistics.document_builder import renderShipmentWorkbooks
        from apps.logistics.models import CompanyProfile

        CompanyProfile.getSolo()
        shipment = Shipment.objects.create(
            order=self.order,
            transport_mode="air",
            payment_type="collect",
            consignee_name="DOC Cust",
            created_by=self.admin,
        )
        ShipmentItem.objects.create(
            shipment=shipment,
            line_no=1,
            description="SAMPLE PART",
            quantity=Decimal("30"),
            qty_per_carton=Decimal("30"),
            cartons=Decimal("1"),
            gross_per_carton=Decimal("0.4"),
            gross_weight=Decimal("0.4"),
            length_cm=Decimal("22"),
            width_cm=Decimal("17"),
            height_cm=Decimal("9"),
            unit_price=Decimal("3"),
            amount=Decimal("90"),
        )
        files = renderShipmentWorkbooks(shipment)
        self.assertEqual(len(files), 1)
        name, content = files[0]
        self.assertTrue(name.endswith(".xlsx"))
        self.assertGreater(len(content), 1000)

        import openpyxl
        from io import BytesIO

        wb = openpyxl.load_workbook(BytesIO(content))
        self.assertIn("1 Pft(PL)", wb.sheetnames)
        self.assertIn("2 GPft(CI)", wb.sheetnames)
        self.assertIn("6.계산기", wb.sheetnames)
        pl = wb["1 Pft(PL)"]
        self.assertTrue(str(pl["A3"].value or "").startswith("="))
        calc = wb["6.계산기"]
        self.assertIn("G25", str(calc["A4"].value or ""))
