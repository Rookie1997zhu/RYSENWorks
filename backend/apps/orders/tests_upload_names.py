from datetime import date

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings

from apps.catalog.models import Customer
from apps.orders.models import Order, StageAttachment

# 线上报错的真实文件名：客户名里带 "Co., Ltd."
NAME = (
    "20261214 到付 Hello Mister LEE Co., Ltd. 헬로 LED PART ACCESSORY ACDC 110220V 10W Sl "
    "10106PCS [shipment:8].xlsx"
)


@override_settings(STORAGES={"default": {"BACKEND": "django.core.files.storage.InMemoryStorage"}})
class StageAttachmentNameTests(TestCase):
    def setUp(self):
        admin = get_user_model().objects.create_user(username="n_admin", password="Passw0rd!", role="admin")
        self.order = Order.objects.create(
            order_no="NAME-1",
            customer=Customer.objects.create(name="NameCo"),
            quantity=1,
            delivery_date=date(2027, 1, 1),
            start_date=date(2026, 12, 1),
            created_by=admin,
        )
        self.user = admin

    def _save(self, name, field="file"):
        att = StageAttachment(
            order=self.order, stage=Order.Stage.SHIPPING, original_name=name[:255], uploaded_by=self.user
        )
        getattr(att, field).save(name, ContentFile(b"x"), save=False)
        att.save()
        return getattr(att, field).name

    def test_dotted_long_name_is_stored(self):
        stored = self._save(NAME)
        self.assertTrue(stored.startswith("stage_files/"))
        self.assertTrue(stored.endswith(".xlsx"))
        self.assertEqual(stored.rsplit("/", 1)[1].count("."), 1)
        self.assertIn("Co_Ltd", stored)

    def test_same_name_twice_gets_distinct_files(self):
        self.assertNotEqual(self._save(NAME), self._save(NAME))

    def test_very_long_multibyte_name_fits_filesystem_limit(self):
        for field, ext in (("file", ".xlsx"), ("preview_pdf", ".pdf")):
            stored = self._save("出货单据.a." * 60 + ext, field)
            self.assertLessEqual(len(stored.rsplit("/", 1)[1].encode("utf-8")), 255)
            self.assertLessEqual(len(stored), 255)
            self.assertTrue(stored.endswith(ext))

    def test_name_without_stem_or_extension(self):
        self.assertTrue(self._save("....pdf").endswith(".pdf"))
        self.assertTrue(self._save("README"))
