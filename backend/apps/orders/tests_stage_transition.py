import tempfile
from datetime import timedelta
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.orders.models import Order, OrderStageTransition

User = get_user_model()

_TEST_MEDIA = tempfile.mkdtemp(prefix="easyerp_stage_sync_")


def _png(name="stage.png"):
    buf = BytesIO()
    Image.new("RGB", (8, 8), color=(10, 20, 30)).save(buf, format="PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


@override_settings(MEDIA_ROOT=_TEST_MEDIA)
class StageTransitionWriteTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="tr-admin", password="pass", role="admin")
        self.customer = Customer.objects.create(name="Transition Co")
        self.client.force_authenticate(self.admin)

    def _createOrder(self, **extra):
        order = Order.objects.create(
            order_no=extra.pop("order_no", "TR-1"),
            name=extra.pop("name", "记录"),
            customer=self.customer,
            created_by=self.admin,
            delivery_date=timezone.localdate() + timedelta(days=7),
            current_stage=extra.pop("current_stage", Order.Stage.ORDER),
            **extra,
        )
        OrderStageTransition.objects.create(
            order=order,
            from_stage="",
            to_stage=Order.Stage.ORDER,
            kind=OrderStageTransition.Kind.CREATE,
            actor=self.admin,
        )
        return order

    def _upload(self, order_id, stage, name="f.png"):
        return self.client.post(
            f"/api/orders/{order_id}/stages/{stage}/attachments/",
            {"file": _png(name)},
            format="multipart",
        )

    def test_create_records_create_transition(self):
        created = self.client.post(
            "/api/orders/",
            {
                "customer": self.customer.id,
                "order_no": "TR-API-1",
                "name": "记录",
                "delivery_date": (timezone.localdate() + timedelta(days=7)).isoformat(),
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        order_id = created.data["data"]["id"]
        self.assertEqual(
            list(OrderStageTransition.objects.filter(order_id=order_id).values_list("kind", "to_stage")),
            [("create", "order")],
        )

    def test_advance_rejected_unless_shipping_for_non_admin(self):
        warehouse = User.objects.create_user(
            username="stage_wh", password="x", role="warehouse"
        )
        self.client.force_authenticate(warehouse)
        order = self._createOrder(order_no="TR-ADV-1", current_stage=Order.Stage.ORDER)
        rejected = self.client.post(f"/api/orders/{order.id}/advance/")
        self.assertEqual(rejected.status_code, 400, rejected.data)
        self.assertEqual(rejected.data["code"], "ORDER_ADVANCE_ONLY_FROM_SHIPPING")
        order.refresh_from_db()
        self.assertEqual(order.current_stage, Order.Stage.ORDER)

        order.current_stage = Order.Stage.PURCHASE
        order.save(update_fields=["current_stage"])
        rejected2 = self.client.post(f"/api/orders/{order.id}/advance/")
        self.assertEqual(rejected2.status_code, 400)
        self.assertEqual(rejected2.data["code"], "ORDER_ADVANCE_ONLY_FROM_SHIPPING")

    def test_admin_can_manually_finish_order_from_any_active_stage(self):
        order = self._createOrder(order_no="TR-ADV-ADMIN", current_stage=Order.Stage.PURCHASE)
        finished = self.client.post(f"/api/orders/{order.id}/advance/")
        self.assertEqual(finished.status_code, 200, finished.data)
        order.refresh_from_db()
        self.assertEqual(order.current_stage, Order.Stage.DONE)
        kinds = list(
            OrderStageTransition.objects.filter(order_id=order.id)
            .order_by("id")
            .values_list("kind", "from_stage", "to_stage")
        )
        self.assertEqual(
            kinds,
            [
                ("create", "", "order"),
                ("advance", "purchase", "done"),
            ],
        )
        again = self.client.post(f"/api/orders/{order.id}/advance/")
        self.assertEqual(again.status_code, 400)
        self.assertEqual(again.data["code"], "ORDER_ALREADY_DONE")

    def test_advance_from_shipping_to_done(self):
        order = self._createOrder(order_no="TR-ADV-2", current_stage=Order.Stage.SHIPPING)
        advanced = self.client.post(f"/api/orders/{order.id}/advance/")
        self.assertEqual(advanced.status_code, 200, advanced.data)
        order.refresh_from_db()
        self.assertEqual(order.current_stage, Order.Stage.DONE)
        kinds = list(
            OrderStageTransition.objects.filter(order_id=order.id)
            .order_by("id")
            .values_list("kind", "from_stage", "to_stage")
        )
        self.assertEqual(
            kinds,
            [
                ("create", "", "order"),
                ("advance", "shipping", "done"),
            ],
        )

    def test_complete_production_from_production_to_shipping(self):
        order = self._createOrder(order_no="TR-PROD-1", current_stage=Order.Stage.PRODUCTION)
        ok_res = self.client.post(f"/api/orders/{order.id}/complete-production/")
        self.assertEqual(ok_res.status_code, 200, ok_res.data)
        order.refresh_from_db()
        self.assertEqual(order.current_stage, Order.Stage.SHIPPING)
        last = OrderStageTransition.objects.filter(order=order).order_by("-id").first()
        self.assertEqual(last.kind, OrderStageTransition.Kind.ADVANCE)
        self.assertEqual(last.from_stage, Order.Stage.PRODUCTION)
        self.assertEqual(last.to_stage, Order.Stage.SHIPPING)

        rejected = self.client.post(f"/api/orders/{order.id}/complete-production/")
        self.assertEqual(rejected.status_code, 400, rejected.data)
        self.assertEqual(rejected.data["code"], "ORDER_COMPLETE_PRODUCTION_ONLY_FROM_PRODUCTION")

    def test_upload_advances_current_stage(self):
        order = self._createOrder(order_no="TR-UP-1", current_stage=Order.Stage.ORDER)
        res = self._upload(order.id, "purchase", "p.png")
        self.assertEqual(res.status_code, 201, res.data)
        order.refresh_from_db()
        self.assertEqual(order.current_stage, Order.Stage.PURCHASE)
        last = OrderStageTransition.objects.filter(order=order).order_by("-id").first()
        self.assertEqual(last.kind, OrderStageTransition.Kind.ADVANCE)
        self.assertEqual(last.from_stage, Order.Stage.ORDER)
        self.assertEqual(last.to_stage, Order.Stage.PURCHASE)

        res2 = self._upload(order.id, "production", "prod.png")
        self.assertEqual(res2.status_code, 201, res2.data)
        order.refresh_from_db()
        self.assertEqual(order.current_stage, Order.Stage.PRODUCTION)

    def test_earlier_stage_upload_keeps_current_stage(self):
        order = self._createOrder(order_no="TR-UP-2", current_stage=Order.Stage.PRODUCTION)
        before_count = OrderStageTransition.objects.filter(order=order).count()
        res = self._upload(order.id, "purchase", "back.png")
        self.assertEqual(res.status_code, 201, res.data)
        order.refresh_from_db()
        self.assertEqual(order.current_stage, Order.Stage.PRODUCTION)
        self.assertEqual(OrderStageTransition.objects.filter(order=order).count(), before_count)

    def test_done_upload_does_not_change_stage(self):
        order = self._createOrder(order_no="TR-UP-3", current_stage=Order.Stage.DONE)
        before_count = OrderStageTransition.objects.filter(order=order).count()
        res = self._upload(order.id, "purchase", "late.png")
        self.assertEqual(res.status_code, 201, res.data)
        order.refresh_from_db()
        self.assertEqual(order.current_stage, Order.Stage.DONE)
        self.assertEqual(OrderStageTransition.objects.filter(order=order).count(), before_count)

    def test_same_stage_upload_no_extra_transition(self):
        order = self._createOrder(order_no="TR-UP-4", current_stage=Order.Stage.PURCHASE)
        before_count = OrderStageTransition.objects.filter(order=order).count()
        res = self._upload(order.id, "purchase", "same.png")
        self.assertEqual(res.status_code, 201, res.data)
        order.refresh_from_db()
        self.assertEqual(order.current_stage, Order.Stage.PURCHASE)
        self.assertEqual(OrderStageTransition.objects.filter(order=order).count(), before_count)

    def test_rollback_still_works(self):
        order = self._createOrder(order_no="TR-RB-1", current_stage=Order.Stage.PURCHASE)
        rolled = self.client.post(f"/api/orders/{order.id}/rollback/")
        self.assertEqual(rolled.status_code, 200, rolled.data)
        order.refresh_from_db()
        self.assertEqual(order.current_stage, Order.Stage.ORDER)
