from datetime import date
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from openpyxl import Workbook
from rest_framework.test import APIClient

from apps.material_arrivals.models import ArrivalImport, ArrivalRow
from apps.material_arrivals.parser import parse_workbook, select_sheet_name
from apps.material_arrivals.parser import ArrivalImportError
from apps.material_arrivals.services import commit_preview

User = get_user_model()

HEADER = [
    "客户订单编号\n(Order No.)",
    "采购单编号",
    "订单日期",
    "物料名称\n(Description)",
    "规格型号\n(Specification)",
    "单价\n(Price)",
    "总价\n(Total Price)",
    "订货数量\n(Q'ty)",
    "交货数量",
    "延期数量",
    "计划交货日期",
    "供应商",
]


def workbook_bytes(sheets):
    workbook = Workbook()
    first = True
    default = workbook.active
    for name, rows in sheets:
        sheet = default if first else workbook.create_sheet(name)
        if first:
            sheet.title = name
            first = False
        for row in rows:
            sheet.append(row)
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def material_sheet(name, data_rows):
    return (
        name,
        [
            ["采购来料明细"],
            HEADER,
            *data_rows,
        ],
    )


def sample_row(order_no="RY-DL-HM-26-010", po=7469, name="硅胶套", spec="黑色", price=2.4, ordered=100, delivered=100):
    return [order_no, po, date(2026, 2, 26), name, spec, price, price * ordered, ordered, delivered, ordered - (delivered or 0), date(2026, 3, 16), "供应商甲"]


@override_settings(STORAGES={"default": {"BACKEND": "django.core.files.storage.InMemoryStorage"}})
class ArrivalImportTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="arr-admin", password="pass", role="admin")
        self.purchase = User.objects.create_user(username="arr-buy", password="pass", role="purchase")
        self.warehouse = User.objects.create_user(username="arr-wh", password="pass", role="warehouse")
        self.customer = User.objects.create_user(username="arr-cust", password="pass", role="customer")

    def _upload(self, user, content, name="来料.xlsx"):
        self.client.force_authenticate(user)
        return self.client.post(
            "/api/material-arrivals/imports/preview/",
            {"file": _file(content, name)},
            format="multipart",
        )

    def _confirm(self, user, token):
        self.client.force_authenticate(user)
        return self.client.post("/api/material-arrivals/imports/", {"preview_token": token}, format="json")

    def test_selects_latest_purchase_sheet_only(self):
        names = ["2025年采购物料", "2026年付款金额", "2026年采购物料", "中茂"]
        self.assertEqual(select_sheet_name(names), "2026年采购物料")
        self.assertEqual(select_sheet_name(["2025年度采购物料", "2024年采购物料"]), "2025年度采购物料")
        with self.assertRaises(ArrivalImportError) as raised:
            select_sheet_name(["2026年付款金额", "Sheet1"])
        self.assertEqual(raised.exception.code, "ARRIVAL_IMPORT_SHEET_NOT_FOUND")

    def test_parse_skips_blank_rows_and_marks_status(self):
        content = workbook_bytes(
            [
                material_sheet(
                    "2026年采购物料",
                    [
                        sample_row(delivered=100),
                        sample_row(name="空交", delivered=None),
                        sample_row(name="部分", ordered=10, delivered=4),
                        [None] * 12,
                    ],
                )
            ]
        )
        parsed = parse_workbook(content)
        self.assertEqual(parsed["sheet_name"], "2026年采购物料")
        statuses = {row["part_name"]: row["status"] for row in parsed["rows"]}
        self.assertEqual(statuses["硅胶套"], "complete")
        self.assertEqual(statuses["空交"], "pending")
        self.assertEqual(statuses["部分"], "partial")
        self.assertEqual(len(parsed["rows"]), 3)

    def test_preview_and_commit_then_search_without_prices_for_warehouse(self):
        content = workbook_bytes([material_sheet("2026年采购物料", [sample_row(), sample_row(name="纸箱", delivered=None)])])
        preview = self._upload(self.purchase, content)
        self.assertEqual(preview.status_code, 200, preview.data)
        self.assertEqual(preview.data["data"]["sheet_name"], "2026年采购物料")
        self.assertEqual(preview.data["data"]["row_count"], 2)
        self.assertEqual(preview.data["data"]["added_count"], 2)
        confirmed = self._confirm(self.purchase, preview.data["data"]["preview_token"])
        self.assertEqual(confirmed.status_code, 200, confirmed.data)
        self.assertEqual(ArrivalRow.objects.count(), 2)

        self.client.force_authenticate(self.warehouse)
        listed = self.client.get("/api/material-arrivals/", {"search": "RY-DL-HM-26-010"})
        self.assertEqual(listed.status_code, 200, listed.data)
        self.assertEqual(len(listed.data["data"]["items"]), 2)
        self.assertNotIn("unit_price", listed.data["data"]["items"][0])
        self.assertNotIn("total_price", listed.data["data"]["items"][0])

        self.client.force_authenticate(self.purchase)
        priced = self.client.get("/api/material-arrivals/", {"search": "纸箱"})
        self.assertEqual(priced.data["data"]["items"][0]["unit_price"], "2.400000")
        self.assertEqual(priced.data["data"]["items"][0]["status"], "pending")

    def test_second_import_counts_updates_and_unread(self):
        first = workbook_bytes([material_sheet("2026年采购物料", [sample_row(delivered=0)])])
        preview = self._upload(self.admin, first)
        self._confirm(self.admin, preview.data["data"]["preview_token"])
        second = workbook_bytes([material_sheet("2026年采购物料", [sample_row(delivered=80)])])
        preview = self._upload(self.admin, second)
        self.assertEqual(preview.data["data"]["updated_count"], 1)
        self.assertEqual(preview.data["data"]["added_count"], 0)
        self.assertEqual(preview.data["data"]["removed_count"], 0)
        self._confirm(self.admin, preview.data["data"]["preview_token"])

        self.client.force_authenticate(self.warehouse)
        unread = self.client.get("/api/material-arrivals/unread/")
        self.assertEqual(unread.data["data"]["unread"], 2)
        seen = unread.data["data"]["seen_import_id"]
        highlighted = self.client.get("/api/material-arrivals/", {"changed": "1", "changed_after": seen})
        self.assertEqual(highlighted.data["data"]["pagination"]["count"], 1)
        self.assertTrue(highlighted.data["data"]["items"][0]["is_changed"])
        cleared = self.client.post("/api/material-arrivals/read/")
        self.assertEqual(cleared.data["data"]["unread"], 0)
        again = self.client.get("/api/material-arrivals/unread/")
        self.assertEqual(again.data["data"]["unread"], 0)

        third = workbook_bytes([material_sheet("2026年采购物料", [sample_row(delivered=100), sample_row(name="新增螺丝", delivered=1)])])
        preview = self._upload(self.admin, third)
        self.assertEqual(preview.data["data"]["changed_count"], 2)
        self._confirm(self.admin, preview.data["data"]["preview_token"])
        self.client.force_authenticate(self.warehouse)
        unread = self.client.get("/api/material-arrivals/unread/")
        self.assertEqual(unread.data["data"]["unread"], 2)

    def test_permissions_and_invalid_file(self):
        content = workbook_bytes([material_sheet("2026年采购物料", [sample_row()])])
        self.client.force_authenticate(None)
        anon = APIClient().post("/api/material-arrivals/imports/preview/", {"file": _file(content)}, format="multipart")
        self.assertEqual(anon.status_code, 401)
        self.client.force_authenticate(self.customer)
        hidden = self.client.get("/api/material-arrivals/")
        self.assertEqual(hidden.status_code, 403)
        denied = self._upload(self.warehouse, content)
        self.assertEqual(denied.status_code, 403)
        bad = self._upload(self.purchase, b"not-a-zip", name="bad.xlsx")
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(bad.data["code"], "ARRIVAL_IMPORT_FILE_INVALID")
        missing = self._upload(
            self.purchase,
            workbook_bytes([("2026年付款金额", [["金额"]])]),
        )
        self.assertEqual(missing.status_code, 400)
        self.assertEqual(missing.data["code"], "ARRIVAL_IMPORT_SHEET_NOT_FOUND")

    def test_list_ordering_covers_columns_and_hides_price_sort(self):
        ArrivalRow.objects.create(
            customer_order_no="B",
            po_no="2",
            part_name="beta",
            specification="宽",
            unit_price="9.000000",
            total_price="90.000000",
            order_qty="10.0000",
            delivered_qty="1.0000",
            delay_qty="9.0000",
            supplier="供应商乙",
            status=ArrivalRow.Status.PENDING,
            row_no=1,
        )
        ArrivalRow.objects.create(
            customer_order_no="A",
            po_no="1",
            part_name="alpha",
            specification="窄",
            unit_price="1.000000",
            total_price="20.000000",
            order_qty="20.0000",
            delivered_qty="20.0000",
            delay_qty="0.0000",
            supplier="供应商甲",
            status=ArrivalRow.Status.COMPLETE,
            row_no=2,
        )

        self.client.force_authenticate(self.purchase)
        by_name = self.client.get("/api/material-arrivals/", {"ordering": "part_name"})
        self.assertEqual([item["part_name"] for item in by_name.data["data"]["items"]], ["alpha", "beta"])
        by_qty = self.client.get("/api/material-arrivals/", {"ordering": "-order_qty"})
        self.assertEqual([item["part_name"] for item in by_qty.data["data"]["items"]], ["alpha", "beta"])
        by_price = self.client.get("/api/material-arrivals/", {"ordering": "-unit_price"})
        self.assertEqual([item["part_name"] for item in by_price.data["data"]["items"]], ["beta", "alpha"])
        fallback = self.client.get("/api/material-arrivals/", {"ordering": "not_a_column"})
        self.assertEqual([item["row_no"] for item in fallback.data["data"]["items"]], [1, 2])

        self.client.force_authenticate(self.warehouse)
        hidden = self.client.get("/api/material-arrivals/", {"ordering": "-unit_price"})
        self.assertNotIn("unit_price", hidden.data["data"]["items"][0])
        self.assertEqual([item["row_no"] for item in hidden.data["data"]["items"]], [1, 2])

    def test_commit_failure_rolls_back(self):
        content = workbook_bytes([material_sheet("2026年采购物料", [sample_row(name="旧行")])])
        preview = self._upload(self.admin, content)
        self._confirm(self.admin, preview.data["data"]["preview_token"])
        replacement = workbook_bytes([material_sheet("2026年采购物料", [sample_row(name="新行")])])
        preview = self._upload(self.admin, replacement)
        token = preview.data["data"]["preview_token"]
        with patch("apps.material_arrivals.services.ArrivalRow.objects.bulk_create", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                commit_preview(token, self.admin, None)
        self.assertEqual(list(ArrivalRow.objects.values_list("part_name", flat=True)), ["旧行"])
        self.assertEqual(ArrivalImport.objects.count(), 1)


def _file(content, name="来料.xlsx"):
    from django.core.files.uploadedfile import SimpleUploadedFile

    return SimpleUploadedFile(name, content, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
