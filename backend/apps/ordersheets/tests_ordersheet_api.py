from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.logistics.models import Shipment
from apps.orders.models import Order
from apps.ordersheets.models import Ordersheet, OrdersheetImage, OrdersheetItem
from apps.proformas.models import ProformaImage, ProformaInvoice, ProformaInvoiceItem


User = get_user_model()


def _png_bytes():
    buf = BytesIO()
    Image.new("RGB", (32, 32), color=(20, 120, 200)).save(buf, format="PNG")
    return buf.getvalue()


@override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
)
class OrdersheetApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(
            username="os_admin", password="admin123", role="admin"
        )
        self.customer = Customer.objects.create(name="HM", name_en="HELLOMISTERLEE")
        self.order = Order.objects.create(
            order_no="RY-OS-TEST-001",
            customer=self.customer,
            delivery_date="2026-04-01",
            start_date="2026-03-01",
            created_by=self.admin,
        )
        self.client.force_authenticate(self.admin)

    def test_create_update_and_list(self):
        url = reverse("order-ordersheets", kwargs={"order_id": self.order.id})
        res = self.client.post(
            url,
            {
                "customer_display": "HELLOMISTERLEE(HKM)",
                "status": "draft",
                "items": [
                    {
                        "description": "LED PART",
                        "model_no": "M-1",
                        "quantity": "10",
                        "spare_quantity": "2",
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.content)
        sheet_id = res.json()["data"]["id"]
        self.assertEqual(res.json()["data"]["items"][0]["description"], "LED PART")

        detail = reverse("ordersheet-detail", kwargs={"ordersheet_id": sheet_id})
        res2 = self.client.patch(
            detail,
            {
                "note": "HAEJOO 1DAY",
                "items": [
                    {
                        "id": res.json()["data"]["items"][0]["id"],
                        "description": "LED PART",
                        "model_no": "M-1",
                        "quantity": "12",
                        "spare_quantity": "2",
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(res2.status_code, 200, res2.content)
        self.assertEqual(res2.json()["data"]["note"], "HAEJOO 1DAY")
        self.assertEqual(Decimal(res2.json()["data"]["items"][0]["quantity"]), Decimal("12"))

        res3 = self.client.get(url)
        self.assertEqual(res3.status_code, 200)
        self.assertEqual(len(res3.json()["data"]), 1)

    @patch("apps.ordersheets.views.enqueue_ordersheet_document_generation")
    def test_generate_document_queues(self, mock_enqueue):
        sheet = Ordersheet.objects.create(order=self.order, created_by=self.admin)
        OrdersheetItem.objects.create(
            ordersheet=sheet, line_no=1, description="A", quantity=Decimal("1")
        )
        url = reverse(
            "ordersheet-generate-document", kwargs={"ordersheet_id": sheet.id}
        )
        res = self.client.post(url)
        self.assertEqual(res.status_code, 200, res.content)
        sheet.refresh_from_db()
        self.assertEqual(sheet.generation_status, Ordersheet.GenerationStatus.PENDING)
        mock_enqueue.assert_called_once()

    def test_prefill_proforma_from_ordersheet(self):
        sheet = Ordersheet.objects.create(order=self.order, created_by=self.admin)
        image = OrdersheetImage(ordersheet=sheet, width=32, height=32)
        image.file.save("t.png", ContentFile(_png_bytes()), save=True)
        OrdersheetItem.objects.create(
            ordersheet=sheet,
            line_no=1,
            description="Battery Pack",
            model_no="900mAh",
            quantity=Decimal("35"),
            spare_quantity=Decimal("5"),
            note_link="http://example.com",
            image=image,
        )
        url = reverse("order-proforma-invoices", kwargs={"order_id": self.order.id})
        res = self.client.post(
            url,
            {
                "customer": self.customer.id,
                "status": "draft",
                "items": [],
                "prefill_from_ordersheet": True,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.content)
        data = res.json()["data"]
        self.assertEqual(len(data["items"]), 1)
        item = data["items"][0]
        self.assertEqual(item["model_name"], "Battery Pack")
        self.assertEqual(item.get("specification") or "", "")
        # quantity + spare_quantity
        self.assertEqual(Decimal(item["quantity"]), Decimal("40"))
        self.assertEqual(Decimal(item["unit_price"]), Decimal("0"))
        self.assertTrue(item.get("image_url"))
        # spare / note_link must not appear on PI
        pi = ProformaInvoice.objects.get(pk=data["id"])
        self.assertEqual(pi.items.count(), 1)
        pi_item = pi.items.first()
        self.assertFalse(hasattr(pi_item, "spare_quantity"))
        pi_image_name = pi_item.image.file.name if pi_item.image_id else None
        self.assertTrue(pi_image_name)

        # deleting Ordersheet image must not break PI copy
        image.file.delete(save=False)
        image.delete()
        pi_item.refresh_from_db()
        self.assertTrue(pi_item.image_id)
        self.assertTrue(pi_item.image.file)

    def test_prefill_shipment_from_ordersheet(self):
        sheet = Ordersheet.objects.create(order=self.order, created_by=self.admin)
        image = OrdersheetImage(ordersheet=sheet, width=32, height=32)
        image.file.save("s.png", ContentFile(_png_bytes()), save=True)
        OrdersheetItem.objects.create(
            ordersheet=sheet,
            line_no=1,
            description="Stick Body",
            model_no="SB-01",
            quantity=Decimal("35"),
            spare_quantity=Decimal("3"),
            image=image,
        )
        url = reverse("order-shipments", kwargs={"order_id": self.order.id})
        res = self.client.post(
            url,
            {
                "transport_mode": "air",
                "payment_type": "collect",
                "items": [
                    {
                        "description": "fallback",
                        "quantity": 1,
                    }
                ],
                "prefill_from_ordersheet": True,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.content)
        data = res.json()["data"]
        self.assertEqual(len(data["items"]), 1)
        item = data["items"][0]
        self.assertEqual(item["description"], "Stick Body")
        # quantity + spare_quantity
        self.assertEqual(Decimal(item["quantity"]), Decimal("38.00"))
        self.assertTrue(item.get("product_photo") or item.get("product_photo_url"))
        # art_no / model not carried
        self.assertFalse(item.get("art_no"))
        shipment = Shipment.objects.get(pk=data["id"])
        self.assertEqual(shipment.items.count(), 1)
        self.assertTrue(shipment.items.first().product_photo_id)

    def test_create_pi_without_ordersheet_unchanged(self):
        url = reverse("order-proforma-invoices", kwargs={"order_id": self.order.id})
        res = self.client.post(
            url,
            {
                "customer": self.customer.id,
                "status": "draft",
                "items": [],
                "prefill_from_ordersheet": True,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual(res.json()["data"]["items"], [])
        self.assertEqual(
            ProformaInvoiceItem.objects.filter(
                proforma_id=res.json()["data"]["id"]
            ).count(),
            0,
        )

    def test_prefill_ordersheet_from_proforma(self):
        pi = ProformaInvoice.objects.create(
            order=self.order,
            customer=self.customer,
            created_by=self.admin,
            pi_no="RE-PI-OS-PRE",
            status="draft",
        )
        image = ProformaImage(proforma=pi, width=32, height=32)
        image.file.save("pi.png", ContentFile(_png_bytes()), save=True)
        ProformaInvoiceItem.objects.create(
            proforma=pi,
            line_no=1,
            model_name="LED PART ACCESSORY",
            specification="should-not-copy",
            quantity=Decimal("5056"),
            unit_price=Decimal("6.5"),
            image=image,
        )
        ProformaInvoiceItem.objects.create(
            proforma=pi,
            line_no=2,
            model_name="Micro Switch LONG",
            quantity=Decimal("5050"),
            unit_price=Decimal("4.35"),
        )
        url = reverse("order-ordersheets", kwargs={"order_id": self.order.id})
        res = self.client.post(url, {"status": "draft", "items": []}, format="json")
        self.assertEqual(res.status_code, 201, res.content)
        data = res.json()["data"]
        self.assertEqual(len(data["items"]), 2)
        first = data["items"][0]
        self.assertEqual(first["description"], "LED PART ACCESSORY")
        self.assertEqual(Decimal(first["quantity"]), Decimal("5056"))
        self.assertEqual(Decimal(first.get("spare_quantity") or 0), Decimal("0"))
        self.assertEqual(first.get("hs_code") or "", "")
        self.assertEqual(first.get("model_no") or "", "")
        self.assertTrue(first.get("image_url"))

        sheet = Ordersheet.objects.get(pk=data["id"])
        item = sheet.items.order_by("line_no").first()
        self.assertTrue(item.image_id)
        self.assertTrue(item.image.file)
        # deleting PI image must not break Ordersheet copy
        image.file.delete(save=False)
        image.delete()
        item.refresh_from_db()
        self.assertTrue(item.image_id)
        self.assertTrue(item.image.file)

    def test_create_ordersheet_without_proforma_empty(self):
        url = reverse("order-ordersheets", kwargs={"order_id": self.order.id})
        res = self.client.post(url, {"status": "draft", "items": []}, format="json")
        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual(res.json()["data"]["items"], [])
        self.assertEqual(
            OrdersheetItem.objects.filter(
                ordersheet_id=res.json()["data"]["id"]
            ).count(),
            0,
        )
