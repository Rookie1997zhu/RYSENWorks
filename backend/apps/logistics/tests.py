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


class ConsigneeAutofillTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="consignee_admin", password="pass12345", role="admin"
        )
        self.warehouse = User.objects.create_user(
            username="consignee_wh", password="pass12345", role="warehouse"
        )
        self.customer = Customer.objects.create(
            name="HELLOMISTERLEE",
            name_en="HELLOMISTERLEE",
            name_ko="헬로우리비스 주식회사",
            address="Old Addr",
            address_en="Room 2004, NH Seoul Tower",
            address_ko="서울 강서구 양천로 570",
            contact="Guk Se Young (국세영팀장님)",
            phone="+82 10 5788 8041",
        )
        from apps.catalog.models import EndCustomer

        self.end = EndCustomer.objects.create(
            customer=self.customer,
            name="END CO",
            name_en="END CO",
            name_ko="엔드고객",
            address_en="End EN Addr",
            address_ko="엔드 주소",
            contact="End Contact",
            phone="+82 10 1111 2222",
        )
        self.product = Product.objects.create(code="C1", name="ConsigneeProd")
        self.order = Order.objects.create(
            order_no="RY-CON-001",
            name="Consignee Order",
            customer=self.customer,
            end_customer=self.end,
            product=self.product,
            quantity=1,
            delivery_date=timezone.localdate(),
            created_by=self.admin,
            current_stage=Order.Stage.SHIPPING,
        )
        self.client = APIClient()
        self.client.force_authenticate(self.warehouse)

    def test_create_defaults_from_end_customer(self):
        resp = self.client.post(
            f"/api/orders/{self.order.id}/shipments/",
            {"transport_mode": "air", "payment_type": "collect", "items": []},
            format="json",
        )
        self.assertEqual(resp.status_code, 201, resp.content)
        data = resp.json()["data"]
        self.assertEqual(data["consignee_name"], "END CO (엔드고객)")
        self.assertEqual(data["consignee_address"], "End EN Addr")
        self.assertEqual(data["consignee_address_ko"], "엔드 주소")
        self.assertEqual(data["consignee_contact"], "End Contact")
        self.assertEqual(data["consignee_phone"], "+82 10 1111 2222")
        self.assertEqual(data["end_customer"], self.end.id)

    def test_create_from_customer_when_selected(self):
        resp = self.client.post(
            f"/api/orders/{self.order.id}/shipments/",
            {
                "transport_mode": "air",
                "payment_type": "collect",
                "customer": self.customer.id,
                "end_customer": None,
                "items": [],
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 201, resp.content)
        data = resp.json()["data"]
        # end_customer explicitly null, but backend may still default from order if not in validated properly
        # When consignee_name empty and end_customer set from order default...
        # We pass end_customer: None - in DRF, null should clear. Check _applyConsigneeDefaults:
        # if "end_customer" not in validated - we passed it as None so it IS in validated.
        # source = end_customer or customer -> customer
        # But wait: create sets end_customer=None from validated, then _applyConsigneeDefaults:
        # if "end_customer" not in validated - False since we passed it
        # source = shipment.end_customer or shipment.customer = customer
        self.assertIsNone(data["end_customer"])
        self.assertEqual(data["consignee_name"], "HELLOMISTERLEE (헬로우리비스 주식회사)")
        self.assertEqual(data["consignee_address"], "Room 2004, NH Seoul Tower")
        self.assertEqual(data["consignee_address_ko"], "서울 강서구 양천로 570")
        self.assertEqual(data["consignee_contact"], "Guk Se Young (국세영팀장님)")

    def test_document_consignee_cells(self):
        from apps.logistics.document_builder import renderShipmentWorkbooks
        from apps.logistics.models import CompanyProfile
        import openpyxl
        from io import BytesIO

        CompanyProfile.getSolo()
        shipment = Shipment.objects.create(
            order=self.order,
            transport_mode="air",
            payment_type="collect",
            customer=self.customer,
            end_customer=self.end,
            consignee_name="HELLOMISTERLEE (헬로우리비스 주식회사)",
            consignee_address="Room 2004, NH Seoul Tower",
            consignee_address_ko="서울 강서구 양천로 570",
            consignee_contact="Guk Se Young (국세영팀장님)",
            consignee_phone="+82 10 5788 8041",
            created_by=self.admin,
        )
        ShipmentItem.objects.create(
            shipment=shipment,
            line_no=1,
            description="SAMPLE",
            quantity=Decimal("1"),
        )
        name, content = renderShipmentWorkbooks(shipment)[0]
        wb = openpyxl.load_workbook(BytesIO(content))
        ci = wb["2 GPft(CI)"]
        self.assertEqual(ci["A7"].value, "HELLOMISTERLEE (헬로우리비스 주식회사)")
        self.assertEqual(ci["A8"].value, "Room 2004, NH Seoul Tower")
        self.assertEqual(ci["A9"].value, "서울 강서구 양천로 570")
        self.assertEqual(ci["A10"].value, "Guk Se Young (국세영팀장님)")
        self.assertIn("TEL", str(ci["A11"].value or ""))
        self.assertIn("5788", str(ci["A11"].value or ""))


def _pngBytes():
    from io import BytesIO
    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (40, 20), (30, 90, 200)).save(buf, format="PNG")
    return buf.getvalue()


def _savePhoto(shipment, name):
    from django.core.files.base import ContentFile
    from apps.logistics.models import ShipmentPhoto

    photo = ShipmentPhoto(shipment=shipment, width=40, height=20)
    photo.file.save(name, ContentFile(_pngBytes()), save=True)
    return photo


class ShipmentPhotoTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="photo_admin", password="pass12345", role="admin"
        )
        self.customer_user = User.objects.create_user(
            username="photo_cust", password="pass12345", role="customer"
        )
        self.customer = Customer.objects.create(name="Photo Cust")
        self.product = Product.objects.create(code="PH1", name="PhotoProd")
        self.order = Order.objects.create(
            order_no="RY-PHOTO-001",
            name="Photo Order",
            customer=self.customer,
            product=self.product,
            quantity=2,
            delivery_date=timezone.localdate(),
            created_by=self.admin,
            current_stage=Order.Stage.SHIPPING,
        )
        self.client = APIClient()

    def _shipment(self, mode="air"):
        return Shipment.objects.create(
            order=self.order,
            transport_mode=mode,
            payment_type="collect",
            consignee_name="Photo Cust",
            created_by=self.admin,
        )

    def test_admin_can_upload_customer_cannot(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        shipment = self._shipment()
        uploaded = SimpleUploadedFile("pack.png", _pngBytes(), content_type="image/png")
        self.client.force_authenticate(self.customer_user)
        denied = self.client.post(
            f"/api/logistics/shipments/{shipment.id}/photos/",
            {"file": uploaded},
            format="multipart",
        )
        self.assertEqual(denied.status_code, 403)

        uploaded = SimpleUploadedFile("pack.png", _pngBytes(), content_type="image/png")
        self.client.force_authenticate(self.admin)
        allowed = self.client.post(
            f"/api/logistics/shipments/{shipment.id}/photos/",
            {"file": uploaded},
            format="multipart",
        )
        self.assertEqual(allowed.status_code, 201, allowed.content)
        self.assertTrue(allowed.json()["data"]["id"])
        self.assertTrue(allowed.json()["data"]["url"])

    def test_cannot_attach_another_shipments_photo(self):
        first = self._shipment()
        second = self._shipment()
        photo = _savePhoto(first, "other.png")
        self.client.force_authenticate(self.admin)
        resp = self.client.patch(
            f"/api/logistics/shipments/{second.id}/",
            {"pre_pack_photo": photo.id, "items": []},
            format="json",
        )
        self.assertEqual(resp.status_code, 400, resp.content)
        self.assertEqual(resp.json()["code"], "VALIDATION_ERROR")

    def test_air_picture_sheet_embeds_three_photos(self):
        import openpyxl
        from io import BytesIO
        from apps.logistics.document_builder import renderShipmentWorkbooks
        from apps.logistics.models import CompanyProfile

        CompanyProfile.getSolo()
        shipment = self._shipment("air")
        ShipmentItem.objects.create(
            shipment=shipment, line_no=1, description="PART", quantity=Decimal("1")
        )
        shipment.pre_pack_photo = _savePhoto(shipment, "pre.png")
        shipment.small_pack_photo = _savePhoto(shipment, "small.png")
        shipment.large_pack_photo = _savePhoto(shipment, "large.png")
        shipment.save()
        _name, content = renderShipmentWorkbooks(shipment)[0]
        wb = openpyxl.load_workbook(BytesIO(content))
        picture = wb["3 PICTURE(照片)"]
        self.assertEqual(len(picture._images), 3)
        self.assertTrue(str(picture["B2"].value or "").startswith("="))

    def test_air_without_photos_leaves_picture_sheet_empty(self):
        import openpyxl
        from io import BytesIO
        from apps.logistics.document_builder import renderShipmentWorkbooks
        from apps.logistics.models import CompanyProfile

        CompanyProfile.getSolo()
        shipment = self._shipment("air")
        ShipmentItem.objects.create(
            shipment=shipment, line_no=1, description="PART", quantity=Decimal("1")
        )
        _name, content = renderShipmentWorkbooks(shipment)[0]
        wb = openpyxl.load_workbook(BytesIO(content))
        picture = wb["3 PICTURE(照片)"]
        self.assertEqual(len(getattr(picture, "_images", []) or []), 0)

    def test_sea_unit_picture_writes_use_and_photos(self):
        import openpyxl
        from io import BytesIO
        from apps.logistics.document_builder import renderShipmentWorkbooks
        from apps.logistics.models import CompanyProfile

        CompanyProfile.getSolo()
        shipment = self._shipment("sea")
        first = ShipmentItem.objects.create(
            shipment=shipment,
            line_no=1,
            description="BOX",
            quantity=Decimal("1"),
            product_use="lamp",
        )
        second = ShipmentItem.objects.create(
            shipment=shipment,
            line_no=2,
            description="CABLE",
            quantity=Decimal("2"),
            product_use="wire",
        )
        first.product_photo = _savePhoto(shipment, "p1.png")
        first.inbox_photo = _savePhoto(shipment, "i1.png")
        first.save()
        second.product_photo = _savePhoto(shipment, "p2.png")
        second.inbox_photo = _savePhoto(shipment, "i2.png")
        second.save()
        shipment = Shipment.objects.prefetch_related("items").get(pk=shipment.id)
        _name, content = renderShipmentWorkbooks(shipment)[0]
        wb = openpyxl.load_workbook(BytesIO(content))
        unit = wb["UNIT PICTURE"]
        self.assertEqual(unit["E2"].value, "lamp")
        self.assertEqual(unit["E3"].value, "wire")
        self.assertEqual(unit.row_dimensions[2].height, 152)
        self.assertEqual(unit.row_dimensions[3].height, 152)
        self.assertEqual(len(unit._images), 4)
