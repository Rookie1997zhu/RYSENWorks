from datetime import date

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.audit.models import AuditLog
from apps.catalog.models import Customer
from apps.logistics.models import Shipment, ShipmentPhoto
from apps.orders.models import Order, StageAttachment

User = get_user_model()


@override_settings(STORAGES={"default": {"BACKEND": "django.core.files.storage.InMemoryStorage"}})
class ShipmentDeleteTests(TestCase):
    def setUp(self):
        self.warehouse = User.objects.create_user(username="sd_wh", password="x", role="warehouse")
        self.purchase = User.objects.create_user(username="sd_pu", password="x", role="purchase")
        self.order = Order.objects.create(
            order_no="SD-1",
            customer=Customer.objects.create(name="SdCo"),
            delivery_date=date(2027, 1, 1),
            created_by=self.warehouse,
        )
        self.shipment = Shipment.objects.create(order=self.order, invoice_no="INV-1")
        self.client = APIClient()
        self.client.force_authenticate(self.warehouse)

    def _delete(self):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.delete(f"/api/logistics/shipments/{self.shipment.id}/")

    def test_delete_removes_photos_keeps_documents_and_audits(self):
        photo = ShipmentPhoto(shipment=self.shipment)
        photo.file.save("p.jpg", ContentFile(b"x"), save=True)
        name = photo.file.name
        document = StageAttachment(
            order=self.order,
            stage=Order.Stage.SHIPPING,
            original_name=f"doc [shipment:{self.shipment.id}].xlsx",
            uploaded_by=self.warehouse,
        )
        document.file.save("doc.xlsx", ContentFile(b"x"), save=True)

        self.assertEqual(self._delete().status_code, 200)

        self.assertFalse(Shipment.objects.filter(pk=self.shipment.pk).exists())
        self.assertFalse(default_storage.exists(name))
        self.assertTrue(StageAttachment.objects.filter(pk=document.pk).exists())
        self.assertTrue(AuditLog.objects.filter(action="delete", order=self.order, target_label="INV-1").exists())

    def test_cannot_delete_while_generating(self):
        for status in (Shipment.GenerationStatus.PENDING, Shipment.GenerationStatus.PROCESSING):
            Shipment.objects.filter(pk=self.shipment.pk).update(generation_status=status)
            res = self._delete()
            self.assertEqual(res.status_code, 409, res.data)
            self.assertEqual(res.data["code"], "LOGISTICS_GENERATION_BUSY")
        self.assertTrue(Shipment.objects.filter(pk=self.shipment.pk).exists())

    def test_requires_delete_permission(self):
        self.client.force_authenticate(self.purchase)
        self.assertEqual(self._delete().status_code, 403)
