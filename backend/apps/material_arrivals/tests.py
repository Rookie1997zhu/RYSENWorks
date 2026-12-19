from datetime import date
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from openpyxl import Workbook
from rest_framework.test import APIClient

from apps.catalog.models import Customer
from apps.material_arrivals.models import ArrivalImport, ArrivalManualComplete, ArrivalRow
from apps.orders.models import Order
from apps.material_arrivals.parser import parse_workbook, select_sheet_name
from apps.material_arrivals.parser import ArrivalImportError
from apps.material_arrivals.services import commit_preview, diff_rows, prune_manual_completes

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
    return [order_no, po, date(2026, 2, 26), name, spec, price, price * ordered, ordered, delivered, (delivered or 0) - ordered, date(2026, 3, 16), "供应商甲"]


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
        second = workbook_bytes([material_sheet("2026年采购物料", [sample_row(ordered=120, delivered=80)])])
        preview = self._upload(self.admin, second)
        self.assertEqual(preview.data["data"]["preserved_delivered_count"], 1)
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
        changed_orders = self.client.get(
            "/api/material-arrivals/orders/",
            {"changed": "1", "changed_after": seen},
        )
        self.assertEqual(changed_orders.status_code, 200, changed_orders.data)
        self.assertEqual(changed_orders.data["data"]["pagination"]["count"], 1)
        self.assertGreater(changed_orders.data["data"]["items"][0]["changed"], 0)
        cleared = self.client.post("/api/material-arrivals/read/")
        self.assertEqual(cleared.data["data"]["unread"], 0)
        again = self.client.get("/api/material-arrivals/unread/")
        self.assertEqual(again.data["data"]["unread"], 0)

        third = workbook_bytes(
            [material_sheet("2026年采购物料", [sample_row(ordered=150, delivered=100), sample_row(name="新增螺丝", delivered=1)])]
        )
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

    def test_order_summary_and_exact_order_filter(self):
        ArrivalRow.objects.create(
            customer_order_no="RY-DL-HM-26-010",
            part_name="硅胶套",
            status=ArrivalRow.Status.COMPLETE,
            plan_date=date(2026, 3, 1),
            row_no=1,
        )
        ArrivalRow.objects.create(
            customer_order_no="RY-DL-HM-26-010",
            part_name="纸箱",
            status=ArrivalRow.Status.PENDING,
            plan_date=date(2026, 4, 1),
            row_no=2,
        )
        ArrivalRow.objects.create(
            customer_order_no="RY-DL-HM-26-010",
            part_name="螺丝",
            status=ArrivalRow.Status.PARTIAL,
            row_no=3,
        )
        ArrivalRow.objects.create(
            customer_order_no="RY-DONE",
            part_name="完成件",
            status=ArrivalRow.Status.COMPLETE,
            row_no=4,
        )
        ArrivalRow.objects.create(
            customer_order_no="RY-1",
            part_name="短号",
            status=ArrivalRow.Status.PENDING,
            row_no=5,
        )
        ArrivalRow.objects.create(
            customer_order_no="RY-10",
            part_name="长号",
            status=ArrivalRow.Status.PENDING,
            row_no=6,
        )

        self.client.force_authenticate(self.warehouse)
        summary = self.client.get("/api/material-arrivals/orders/")
        self.assertEqual(summary.status_code, 200, summary.data)
        by_order = {item["customer_order_no"]: item for item in summary.data["data"]["items"]}
        target = by_order["RY-DL-HM-26-010"]
        self.assertEqual(target["total"], 3)
        self.assertEqual(target["complete"], 1)
        self.assertEqual(target["partial"], 1)
        self.assertEqual(target["pending"], 1)
        self.assertEqual(target["latest_plan_date"], "2026-04-01")

        searched = self.client.get("/api/material-arrivals/orders/", {"search": "纸箱"})
        self.assertEqual(len(searched.data["data"]["items"]), 1)
        self.assertEqual(searched.data["data"]["items"][0]["total"], 3)

        opened = self.client.get("/api/material-arrivals/orders/", {"status": "open"})
        opened_nos = {item["customer_order_no"] for item in opened.data["data"]["items"]}
        self.assertIn("RY-DL-HM-26-010", opened_nos)
        self.assertNotIn("RY-DONE", opened_nos)

        exact = self.client.get("/api/material-arrivals/", {"order_no": "RY-1"})
        self.assertEqual([item["customer_order_no"] for item in exact.data["data"]["items"]], ["RY-1"])

        self.client.force_authenticate(self.customer)
        denied = self.client.get("/api/material-arrivals/orders/")
        self.assertEqual(denied.status_code, 403)

    def test_previous_values_permissions_and_removed_rows(self):
        original = sample_row(delivered=0)
        changed = sample_row(delivered=0)
        changed[6] = 999
        first = workbook_bytes([material_sheet("2026年采购物料", [original, sample_row(name="将被删除")])])
        preview = self._upload(self.purchase, first)
        self._confirm(self.purchase, preview.data["data"]["preview_token"])

        second = workbook_bytes([material_sheet("2026年采购物料", [changed])])
        preview = self._upload(self.purchase, second)
        example = preview.data["data"]["examples"][0]
        self.assertEqual(example["change_kind"], "updated")
        self.assertEqual(example["changes"]["total_price"][1], "999")
        self.assertTrue(any(item["change_kind"] == "removed" for item in preview.data["data"]["examples"]))
        self._confirm(self.purchase, preview.data["data"]["preview_token"])

        self.client.force_authenticate(self.purchase)
        priced = self.client.get("/api/material-arrivals/", {"changed_after": 0, "search": "硅胶套"})
        previous = priced.data["data"]["items"][0]["previous_values"]
        self.assertIn("total_price", previous)
        self.assertEqual(priced.data["data"]["items"][0]["change_kind"], "updated")

        self.client.force_authenticate(self.warehouse)
        hidden = self.client.get("/api/material-arrivals/", {"changed_after": 0, "search": "硅胶套"})
        self.assertNotIn("total_price", hidden.data["data"]["items"][0])
        self.assertNotIn("total_price", hidden.data["data"]["items"][0]["previous_values"])

        removed = self.client.get("/api/material-arrivals/removed/", {"changed_after": 0})
        self.assertEqual(removed.status_code, 200, removed.data)
        names = [row["part_name"] for group in removed.data["data"]["items"] for row in group["rows"]]
        self.assertIn("将被删除", names)

        third = workbook_bytes([material_sheet("2026年采购物料", [changed])])
        preview = self._upload(self.admin, third)
        self._confirm(self.admin, preview.data["data"]["preview_token"])
        kept = ArrivalRow.objects.get(part_name="硅胶套")
        self.assertEqual(kept.change_kind, "updated")
        self.assertIn("total_price", kept.previous_values)
        self.assertNotEqual(kept.changed_import_id, ArrivalImport.objects.order_by("-id").first().pk)

        old_rows = [
            {
                "customer_order_no": str(index),
                "po_no": "",
                "part_name": "物料",
                "specification": "",
                "unit_price": None,
            }
            for index in range(501)
        ]
        truncated = diff_rows(old_rows, [])
        self.assertEqual(truncated["removed_count"], 501)
        self.assertTrue(truncated["removed_truncated"])
        self.assertEqual(len(truncated["removed_rows"]), 500)

    def test_order_link_uses_normalized_number(self):
        customer = Customer.objects.create(name="来料客户")
        today = timezone.localdate()
        linked = Order.objects.create(
            order_no="ry-dl-hm-26-010",
            name="已关联",
            customer=customer,
            created_by=self.admin,
            delivery_date=today,
        )
        ArrivalRow.objects.create(
            customer_order_no=" RY-DL-HM-26-010 ",
            part_name="硅胶套",
            status=ArrivalRow.Status.COMPLETE,
            row_no=1,
        )
        ArrivalRow.objects.create(
            customer_order_no=" RY-DL-HM-26-010 ",
            part_name="纸箱",
            status=ArrivalRow.Status.PENDING,
            row_no=2,
        )
        ArrivalRow.objects.create(
            customer_order_no="ry-x",
            part_name="大小写甲",
            status=ArrivalRow.Status.PENDING,
            row_no=3,
        )
        ArrivalRow.objects.create(
            customer_order_no="RY-X",
            part_name="大小写乙",
            status=ArrivalRow.Status.PENDING,
            row_no=4,
        )
        ArrivalRow.objects.create(
            customer_order_no="RY-DL-HM-25-019X",
            part_name="后缀",
            status=ArrivalRow.Status.PENDING,
            row_no=5,
        )
        ArrivalRow.objects.create(
            customer_order_no="",
            part_name="无订单号",
            status=ArrivalRow.Status.PENDING,
            row_no=6,
        )
        ArrivalRow.objects.create(
            customer_order_no="RY-1",
            part_name="短号",
            status=ArrivalRow.Status.PENDING,
            row_no=7,
        )
        ArrivalRow.objects.create(
            customer_order_no="RY-10",
            part_name="长号",
            status=ArrivalRow.Status.PENDING,
            row_no=8,
        )

        self.client.force_authenticate(self.warehouse)
        status = self.client.get("/api/material-arrivals/order-status/", {"order_nos": "ry-dl-hm-26-010,MISSING"})
        self.assertEqual(status.status_code, 200, status.data)
        self.assertEqual(set(status.data["data"]["items"]), {"ry-dl-hm-26-010"})
        self.assertEqual(status.data["data"]["items"]["ry-dl-hm-26-010"]["total"], 2)
        self.assertEqual(status.data["data"]["items"]["ry-dl-hm-26-010"]["pending"], 1)
        too_many = ",".join(f"N{index}" for index in range(101))
        rejected = self.client.get("/api/material-arrivals/order-status/", {"order_nos": too_many})
        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(rejected.data["code"], "VALIDATION_ERROR")

        summary = self.client.get("/api/material-arrivals/orders/", {"search": "硅胶套"})
        self.assertEqual(summary.data["data"]["items"][0]["order_id"], linked.id)
        suffix = self.client.get("/api/material-arrivals/orders/", {"search": "RY-DL-HM-25-019X"})
        self.assertIsNone(suffix.data["data"]["items"][0]["order_id"])

        unmatched = self.client.get("/api/material-arrivals/unmatched/", {"page_size": 100})
        by_no = {item["customer_order_no"].strip().upper(): item for item in unmatched.data["data"]["items"]}
        self.assertNotIn("RY-DL-HM-26-010", by_no)
        self.assertNotIn("", by_no)
        self.assertEqual(by_no["RY-X"]["row_count"], 2)
        self.assertIn("RY-DL-HM-25-019X", by_no)

        exact = self.client.get("/api/material-arrivals/", {"order_no": " ry-1 "})
        self.assertEqual([item["part_name"] for item in exact.data["data"]["items"]], ["短号"])
        self.assertEqual(
            exact.data["data"]["status"],
            {"total": 1, "complete": 0, "partial": 0, "pending": 1},
        )
        with_status = self.client.get("/api/material-arrivals/", {"order_no": "ry-dl-hm-26-010", "page_size": 100})
        self.assertEqual(with_status.data["data"]["status"]["total"], 2)
        self.assertEqual(with_status.data["data"]["status"]["pending"], 1)
        missing = self.client.get("/api/material-arrivals/", {"order_no": "MISSING-ORDER"})
        self.assertEqual(missing.data["data"]["items"], [])
        self.assertIsNone(missing.data["data"]["status"])

        self.client.force_authenticate(self.customer)
        denied = self.client.get("/api/material-arrivals/order-status/", {"order_nos": "RY-1"})
        self.assertEqual(denied.status_code, 403)
        denied_unmatched = self.client.get("/api/material-arrivals/unmatched/")
        self.assertEqual(denied_unmatched.status_code, 403)

    def test_order_bucket_splits_linked_and_unlinked(self):
        customer = Customer.objects.create(name="归类客户")
        today = timezone.localdate()
        Order.objects.create(
            order_no="RY-DONE",
            name="已完成",
            customer=customer,
            created_by=self.admin,
            delivery_date=today,
        )
        Order.objects.create(
            order_no="ry-open",
            name="未完成",
            customer=customer,
            created_by=self.admin,
            delivery_date=today,
        )
        Order.objects.create(
            order_no="RY-DL-HM-25-019",
            name="无后缀",
            customer=customer,
            created_by=self.admin,
            delivery_date=today,
        )
        rows = [
            ("RY-DONE", "完成甲", ArrivalRow.Status.COMPLETE),
            ("RY-DONE", "完成乙", ArrivalRow.Status.COMPLETE),
            (" RY-OPEN ", "未完已到", ArrivalRow.Status.COMPLETE),
            (" RY-OPEN ", "未完未到", ArrivalRow.Status.PENDING),
            ("RY-MISS", "未关联已到", ArrivalRow.Status.COMPLETE),
            ("ry-miss", "未关联大小写", ArrivalRow.Status.PENDING),
            ("RY-DL-HM-25-019X", "后缀", ArrivalRow.Status.COMPLETE),
            ("", "空号", ArrivalRow.Status.PENDING),
        ]
        for index, (order_no, part_name, status) in enumerate(rows, start=1):
            ArrivalRow.objects.create(
                customer_order_no=order_no,
                part_name=part_name,
                status=status,
                row_no=index,
            )

        self.client.force_authenticate(self.warehouse)

        def names(path, bucket, **extra):
            response = self.client.get(path, {"bucket": bucket, "page_size": 100, **extra})
            self.assertEqual(response.status_code, 200, response.data)
            return response.data["data"]["items"]

        complete_orders = {item["customer_order_no"] for item in names("/api/material-arrivals/orders/", "complete")}
        open_orders = {item["customer_order_no"] for item in names("/api/material-arrivals/orders/", "open")}
        unlinked_orders = {item["customer_order_no"] for item in names("/api/material-arrivals/orders/", "unlinked")}
        self.assertEqual(complete_orders, {"RY-DONE"})
        self.assertEqual(open_orders, {" RY-OPEN "})
        self.assertEqual(unlinked_orders, {"RY-MISS", "ry-miss", "RY-DL-HM-25-019X"})

        self.assertEqual(
            {item["part_name"] for item in names("/api/material-arrivals/", "complete")},
            {"完成甲", "完成乙"},
        )
        self.assertEqual(
            {item["part_name"] for item in names("/api/material-arrivals/", "open")},
            {"未完已到", "未完未到"},
        )
        self.assertEqual(
            {item["part_name"] for item in names("/api/material-arrivals/", "unlinked")},
            {"未关联已到", "未关联大小写", "后缀"},
        )
        searched = names("/api/material-arrivals/", "open", search="未完已到")
        self.assertEqual([item["part_name"] for item in searched], ["未完已到"])
        self.assertEqual(names("/api/material-arrivals/", "complete", search="未完已到"), [])

        ignored = names("/api/material-arrivals/orders/", "open", status="complete")
        self.assertEqual({item["customer_order_no"] for item in ignored}, {" RY-OPEN "})

        self.client.force_authenticate(self.customer)
        denied_lines = self.client.get("/api/material-arrivals/", {"bucket": "open"})
        denied_orders = self.client.get("/api/material-arrivals/orders/", {"bucket": "open"})
        self.assertEqual(denied_lines.status_code, 403)
        self.assertEqual(denied_orders.status_code, 403)

    def test_manual_complete_files_unlinked_ready_orders(self):
        customer = Customer.objects.create(name="确认客户")
        Order.objects.create(
            order_no="RY-SYS",
            name="已关联",
            customer=customer,
            created_by=self.admin,
            delivery_date=timezone.localdate(),
        )
        rows = [
            ("RY-BOTH", "甲", ArrivalRow.Status.COMPLETE),
            ("ry-both", "乙", ArrivalRow.Status.COMPLETE),
            ("RY-MISS", "未完", ArrivalRow.Status.PENDING),
            ("RY-SYS", "已关联", ArrivalRow.Status.COMPLETE),
            ("RY-KEEP", "保留", ArrivalRow.Status.COMPLETE),
        ]
        for index, (order_no, part_name, status) in enumerate(rows, start=1):
            ArrivalRow.objects.create(
                customer_order_no=order_no,
                part_name=part_name,
                status=status,
                row_no=index,
            )

        self.client.force_authenticate(self.warehouse)

        def order_nos(bucket):
            response = self.client.get("/api/material-arrivals/orders/", {"bucket": bucket, "page_size": 100})
            self.assertEqual(response.status_code, 200, response.data)
            return {item["customer_order_no"] for item in response.data["data"]["items"]}

        def line_names(bucket):
            response = self.client.get("/api/material-arrivals/", {"bucket": bucket, "page_size": 100})
            self.assertEqual(response.status_code, 200, response.data)
            return {item["part_name"] for item in response.data["data"]["items"]}

        not_ready = self.client.post(
            "/api/material-arrivals/manual-completes/",
            {"customer_order_no": "RY-MISS"},
            format="json",
        )
        self.assertEqual(not_ready.status_code, 400)
        self.assertEqual(not_ready.data["code"], "ARRIVAL_MANUAL_COMPLETE_NOT_READY")
        self.assertFalse(ArrivalManualComplete.objects.filter(norm_no="RY-MISS").exists())
        self.assertIn("RY-MISS", order_nos("unlinked"))

        linked = self.client.post(
            "/api/material-arrivals/manual-completes/",
            {"customer_order_no": "RY-SYS"},
            format="json",
        )
        self.assertEqual(linked.status_code, 400)
        self.assertEqual(linked.data["code"], "ARRIVAL_MANUAL_COMPLETE_LINKED")
        self.assertIn("RY-SYS", order_nos("complete"))
        self.assertFalse(ArrivalManualComplete.objects.filter(norm_no="RY-SYS").exists())

        missing = self.client.post(
            "/api/material-arrivals/manual-completes/",
            {"customer_order_no": "NO-SUCH"},
            format="json",
        )
        self.assertEqual(missing.status_code, 400)
        self.assertEqual(missing.data["code"], "ARRIVAL_MANUAL_COMPLETE_NOT_FOUND")

        blank = self.client.post(
            "/api/material-arrivals/manual-completes/",
            {"customer_order_no": "  "},
            format="json",
        )
        self.assertEqual(blank.status_code, 400)
        self.assertEqual(blank.data["code"], "VALIDATION_ERROR")

        done = self.client.post(
            "/api/material-arrivals/manual-completes/",
            {"customer_order_no": " ry-both "},
            format="json",
        )
        self.assertEqual(done.status_code, 200, done.data)
        again = self.client.post(
            "/api/material-arrivals/manual-completes/",
            {"customer_order_no": "RY-BOTH"},
            format="json",
        )
        self.assertEqual(again.status_code, 200, again.data)
        self.assertEqual(ArrivalManualComplete.objects.filter(norm_no="RY-BOTH").count(), 1)
        self.assertEqual(order_nos("unlinked"), {"RY-MISS", "RY-KEEP"})
        self.assertEqual(order_nos("complete"), {"RY-SYS", "RY-BOTH", "ry-both"})
        self.assertTrue({"甲", "乙"} <= line_names("complete"))
        self.assertFalse({"甲", "乙"} & line_names("unlinked"))

        self.client.force_authenticate(self.customer)
        denied = self.client.post(
            "/api/material-arrivals/manual-completes/",
            {"customer_order_no": "RY-KEEP"},
            format="json",
        )
        self.assertEqual(denied.status_code, 403)

        self.client.force_authenticate(self.warehouse)
        kept = self.client.post(
            "/api/material-arrivals/manual-completes/",
            {"customer_order_no": "RY-KEEP"},
            format="json",
        )
        self.assertEqual(kept.status_code, 200, kept.data)

        still_ready = workbook_bytes(
            [material_sheet("2026年采购物料", [sample_row(order_no="RY-KEEP", name="保留", delivered=100)])]
        )
        preview = self._upload(self.admin, still_ready)
        confirmed = self._confirm(self.admin, preview.data["data"]["preview_token"])
        self.assertEqual(confirmed.status_code, 200, confirmed.data)
        self.assertTrue(ArrivalManualComplete.objects.filter(norm_no="RY-KEEP").exists())
        self.assertFalse(ArrivalManualComplete.objects.filter(norm_no="RY-BOTH").exists())
        self.client.force_authenticate(self.warehouse)
        self.assertIn("RY-KEEP", order_nos("complete"))

        # 系统已有交货时导入不会覆盖；用手改交货归零后再 prune 验证齐料标记清理
        keep_row = ArrivalRow.objects.get(customer_order_no="RY-KEEP", part_name="保留")
        self.client.force_authenticate(self.warehouse)
        cleared = self.client.patch(
            f"/api/material-arrivals/{keep_row.id}/",
            {"delta": -100},
            format="json",
        )
        self.assertEqual(cleared.status_code, 200, cleared.data)
        prune_manual_completes()
        self.assertFalse(ArrivalManualComplete.objects.filter(norm_no="RY-KEEP").exists())
        self.assertIn("RY-KEEP", order_nos("unlinked"))
        self.assertNotIn("RY-KEEP", order_nos("complete"))


class ArrivalImportPreserveDeliveredTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="pres-admin", password="pass", role="admin")
        self.warehouse = User.objects.create_user(username="pres-wh", password="pass", role="warehouse")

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

    def test_blank_excel_delivered_keeps_system_qty_and_manual_at(self):
        first = workbook_bytes(
            [material_sheet("2026年采购物料", [sample_row(order_no="RY-PRES", name="垫片", ordered=100, delivered=0)])]
        )
        preview = self._upload(self.admin, first)
        self._confirm(self.admin, preview.data["data"]["preview_token"])
        row = ArrivalRow.objects.get(customer_order_no="RY-PRES", part_name="垫片")
        self.client.force_authenticate(self.warehouse)
        patched = self.client.patch(
            f"/api/material-arrivals/{row.id}/",
            {"delta": 100},
            format="json",
        )
        self.assertEqual(patched.status_code, 200, patched.data)
        row.refresh_from_db()
        self.assertEqual(row.delivered_qty, Decimal("100.0000"))
        self.assertEqual(row.status, ArrivalRow.Status.COMPLETE)
        self.assertIsNotNone(row.manual_changed_at)
        kept_at = row.manual_changed_at

        blank = workbook_bytes(
            [material_sheet("2026年采购物料", [sample_row(order_no="RY-PRES", name="垫片", ordered=100, delivered=None)])]
        )
        preview = self._upload(self.admin, blank)
        self.assertEqual(preview.status_code, 200, preview.data)
        self.assertEqual(preview.data["data"]["preserved_delivered_count"], 1)
        self.assertEqual(preview.data["data"]["updated_count"], 0)
        confirmed = self._confirm(self.admin, preview.data["data"]["preview_token"])
        self.assertEqual(confirmed.status_code, 200, confirmed.data)
        row = ArrivalRow.objects.get(customer_order_no="RY-PRES", part_name="垫片")
        self.assertEqual(row.delivered_qty, Decimal("100.0000"))
        self.assertEqual(row.status, ArrivalRow.Status.COMPLETE)
        self.assertEqual(row.manual_changed_at, kept_at)

    def test_excel_delivered_does_not_overwrite_system(self):
        first = workbook_bytes(
            [material_sheet("2026年采购物料", [sample_row(order_no="RY-OVR", name="螺母", ordered=100, delivered=100)])]
        )
        preview = self._upload(self.admin, first)
        self._confirm(self.admin, preview.data["data"]["preview_token"])
        row = ArrivalRow.objects.get(customer_order_no="RY-OVR", part_name="螺母")
        self.client.force_authenticate(self.warehouse)
        patched = self.client.patch(f"/api/material-arrivals/{row.id}/", {"delta": -50}, format="json")
        self.assertEqual(patched.status_code, 200, patched.data)
        row.refresh_from_db()
        self.assertEqual(row.delivered_qty, Decimal("50.0000"))
        self.assertIsNotNone(row.manual_changed_at)
        kept_at = row.manual_changed_at

        changed = workbook_bytes(
            [material_sheet("2026年采购物料", [sample_row(order_no="RY-OVR", name="螺母", ordered=100, delivered=30)])]
        )
        preview = self._upload(self.admin, changed)
        self.assertEqual(preview.status_code, 200, preview.data)
        self.assertEqual(preview.data["data"]["preserved_delivered_count"], 1)
        self.assertEqual(preview.data["data"]["updated_count"], 0)
        confirmed = self._confirm(self.admin, preview.data["data"]["preview_token"])
        self.assertEqual(confirmed.status_code, 200, confirmed.data)
        row = ArrivalRow.objects.get(customer_order_no="RY-OVR", part_name="螺母")
        self.assertEqual(row.delivered_qty, Decimal("50.0000"))
        self.assertEqual(row.status, ArrivalRow.Status.PARTIAL)
        self.assertEqual(row.manual_changed_at, kept_at)

    def test_diff_rows_preserve_even_when_excel_has_qty(self):
        old_rows = [
            {
                "customer_order_no": "RY-D",
                "po_no": "1",
                "part_name": "A",
                "specification": "",
                "unit_price": Decimal("1.000000"),
                "order_date": date(2026, 1, 1),
                "total_price": Decimal("100.000000"),
                "order_qty": Decimal("100.0000"),
                "delivered_qty": Decimal("80.0000"),
                "delay_qty": Decimal("-20.0000"),
                "plan_date": date(2026, 2, 1),
                "supplier": "甲",
                "status": "partial",
                "manual_changed_at": timezone.now(),
            }
        ]
        new_rows = [
            {
                "customer_order_no": "RY-D",
                "po_no": "1",
                "part_name": "A",
                "specification": "",
                "unit_price": Decimal("1.000000"),
                "order_date": date(2026, 1, 1),
                "total_price": Decimal("100.000000"),
                "order_qty": Decimal("100.0000"),
                "delivered_qty": Decimal("30.0000"),
                "delay_qty": Decimal("70.0000"),
                "plan_date": date(2026, 2, 1),
                "supplier": "甲",
                "status": "partial",
            }
        ]
        result = diff_rows(old_rows, new_rows)
        self.assertEqual(result["preserved_delivered_count"], 1)
        self.assertEqual(result["updated_count"], 0)
        self.assertEqual(new_rows[0]["delivered_qty"], Decimal("80.0000"))
        self.assertEqual(new_rows[0]["status"], "partial")
        self.assertEqual(new_rows[0]["delay_qty"], Decimal("-20.0000"))


class ArrivalDeliveredQtyPatchTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="qty-admin", password="pass", role="admin")
        self.purchase = User.objects.create_user(username="qty-buy", password="pass", role="purchase")
        self.warehouse = User.objects.create_user(username="qty-wh", password="pass", role="warehouse")
        self.production = User.objects.create_user(username="qty-prod", password="pass", role="production")
        self.customer = User.objects.create_user(username="qty-cust", password="pass", role="customer")
        self.row = ArrivalRow.objects.create(
            customer_order_no="RY-QTY-1",
            part_name="螺丝",
            order_qty="100.0000",
            delivered_qty="10.0000",
            delay_qty="-90.0000",
            status=ArrivalRow.Status.PARTIAL,
            row_no=1,
        )

    def test_patch_delta_sets_complete_partial_pending(self):
        self.client.force_authenticate(self.purchase)
        complete = self.client.patch(
            f"/api/material-arrivals/{self.row.id}/",
            {"delta": 90},
            format="json",
        )
        self.assertEqual(complete.status_code, 200, complete.data)
        self.assertEqual(complete.data["data"]["status"], "complete")
        self.assertEqual(complete.data["data"]["delivered_qty"], "100.0000")
        self.assertEqual(complete.data["data"]["delay_qty"], "0.0000")
        self.row.refresh_from_db()
        self.assertEqual(self.row.status, ArrivalRow.Status.COMPLETE)

        partial = self.client.patch(
            f"/api/material-arrivals/{self.row.id}/",
            {"delta": -60},
            format="json",
        )
        self.assertEqual(partial.status_code, 200, partial.data)
        self.assertEqual(partial.data["data"]["status"], "partial")
        self.assertEqual(partial.data["data"]["delivered_qty"], "40.0000")
        self.assertEqual(partial.data["data"]["delay_qty"], "-60.0000")

        pending = self.client.patch(
            f"/api/material-arrivals/{self.row.id}/",
            {"delta": -40},
            format="json",
        )
        self.assertEqual(pending.status_code, 200, pending.data)
        self.assertEqual(pending.data["data"]["status"], "pending")
        self.assertEqual(pending.data["data"]["delivered_qty"], "0.0000")
        self.assertEqual(pending.data["data"]["delay_qty"], "-100.0000")

    def test_patch_rejects_invalid_delta_and_forbidden_roles(self):
        self.client.force_authenticate(self.purchase)
        below_zero = self.client.patch(
            f"/api/material-arrivals/{self.row.id}/",
            {"delta": -11},
            format="json",
        )
        self.assertEqual(below_zero.status_code, 400)
        self.assertEqual(below_zero.data["code"], "VALIDATION_ERROR")

        zero = self.client.patch(
            f"/api/material-arrivals/{self.row.id}/",
            {"delta": 0},
            format="json",
        )
        self.assertEqual(zero.status_code, 400)

        non_int = self.client.patch(
            f"/api/material-arrivals/{self.row.id}/",
            {"delta": "1.5"},
            format="json",
        )
        self.assertEqual(non_int.status_code, 400)

        self.client.force_authenticate(self.warehouse)
        ok_wh = self.client.patch(
            f"/api/material-arrivals/{self.row.id}/",
            {"delta": 1},
            format="json",
        )
        self.assertEqual(ok_wh.status_code, 200, ok_wh.data)
        self.assertEqual(ok_wh.data["data"]["delivered_qty"], "11.0000")

        self.client.force_authenticate(self.production)
        denied_prod = self.client.patch(
            f"/api/material-arrivals/{self.row.id}/",
            {"delta": 1},
            format="json",
        )
        self.assertEqual(denied_prod.status_code, 403)

        self.client.force_authenticate(self.customer)
        denied_cust = self.client.patch(
            f"/api/material-arrivals/{self.row.id}/",
            {"delta": 1},
            format="json",
        )
        self.assertEqual(denied_cust.status_code, 403)

        self.client.force_authenticate(self.admin)
        ok_admin = self.client.patch(
            f"/api/material-arrivals/{self.row.id}/",
            {"delta": 89},
            format="json",
        )
        self.assertEqual(ok_admin.status_code, 200, ok_admin.data)
        self.assertEqual(ok_admin.data["data"]["status"], "complete")

    def test_manual_adjust_shows_in_changed_filter_and_unread(self):
        from datetime import timedelta

        from django.utils import timezone

        from apps.material_arrivals.models import ArrivalReadState
        from apps.material_arrivals.services import localDayStart, unread_count

        self.client.force_authenticate(self.warehouse)
        before_unread = unread_count(self.warehouse)
        patched = self.client.patch(
            f"/api/material-arrivals/{self.row.id}/",
            {"delta": 5},
            format="json",
        )
        self.assertEqual(patched.status_code, 200, patched.data)
        self.assertTrue(patched.data["data"]["is_changed"])
        self.assertEqual(patched.data["data"]["change_kind"], "updated")
        self.assertEqual(patched.data["data"]["previous_values"].get("delivered_qty"), "10.0000")

        changed = self.client.get("/api/material-arrivals/", {"changed": "1", "changed_after": 0})
        self.assertEqual(changed.status_code, 200, changed.data)
        ids = [row["id"] for row in changed.data["data"]["items"]]
        self.assertIn(self.row.id, ids)
        self.assertGreater(unread_count(self.warehouse), before_unread)

        ArrivalReadState.objects.update_or_create(
            user=self.warehouse,
            defaults={"last_seen_import": None, "seen_at": timezone.now()},
        )
        self.assertEqual(unread_count(self.warehouse), before_unread)

        still = self.client.get("/api/material-arrivals/", {"changed": "1", "changed_after": 0})
        self.assertIn(self.row.id, [row["id"] for row in still.data["data"]["items"]])

        self.row.refresh_from_db()
        self.row.manual_changed_at = localDayStart() - timedelta(days=1)
        self.row.save(update_fields=["manual_changed_at"])
        old_day = self.client.get("/api/material-arrivals/", {"changed": "1", "changed_after": 0})
        self.assertNotIn(self.row.id, [row["id"] for row in old_day.data["data"]["items"]])


class ArrivalTranslationTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.warehouse = User.objects.create_user(username="tr-wh", password="pass", role="warehouse")
        self.customer = User.objects.create_user(username="tr-cust", password="pass", role="customer")

    @patch("apps.material_arrivals.views.translate_fields", side_effect=lambda fields, target_lang, user_id=None: dict(fields))
    def test_echoes_fields_for_internal_user(self, mocked):
        self.client.force_authenticate(self.warehouse)
        response = self.client.post(
            "/api/material-arrivals/translations/",
            {"target_lang": "ko-KR", "fields": {"8:part_name": "硅胶套", "8:supplier": "  "}},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["data"]["fields"], {"8:part_name": "硅胶套"})
        mocked.assert_called_once()

    def test_blank_fields_skip_model(self):
        self.client.force_authenticate(self.warehouse)
        with patch("apps.material_arrivals.views.translate_fields") as mocked:
            response = self.client.post(
                "/api/material-arrivals/translations/",
                {"target_lang": "zh-CN", "fields": {"1:part_name": "  "}},
                format="json",
            )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["data"]["fields"], {})
        mocked.assert_not_called()

    def test_customer_forbidden_and_bad_language(self):
        self.client.force_authenticate(self.customer)
        denied = self.client.post(
            "/api/material-arrivals/translations/",
            {"target_lang": "ko-KR", "fields": {"1:part_name": "硅胶套"}},
            format="json",
        )
        self.assertEqual(denied.status_code, 403)

        self.client.force_authenticate(self.warehouse)
        rejected = self.client.post(
            "/api/material-arrivals/translations/",
            {"target_lang": "en-US", "fields": {"1:part_name": "硅胶套"}},
            format="json",
        )
        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(rejected.data["code"], "VALIDATION_ERROR")

    @override_settings(GEMINI_TRANSLATE_MAX_CHARS=4)
    @patch("apps.material_arrivals.views.translate_fields", side_effect=lambda fields, target_lang, user_id=None: dict(fields))
    def test_splits_when_over_char_limit(self, mocked):
        self.client.force_authenticate(self.warehouse)
        response = self.client.post(
            "/api/material-arrivals/translations/",
            {"target_lang": "zh-CN", "fields": {"1:part_name": "硅胶套", "1:specification": "黑色件"}},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(mocked.call_count, 2)
        self.assertEqual(
            response.data["data"]["fields"],
            {"1:part_name": "硅胶套", "1:specification": "黑色件"},
        )


class ArrivalListSummaryTests(TestCase):
    """列表附带的统计：覆盖全部来料行，不随筛选变化。"""

    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(username="sum-admin", password="pass", role="admin")
        rows = [("完成件", 10, 10, "complete"), ("部分件", 10, 4, "partial"), ("未到件", 10, 0, "pending")]
        for index, (name, ordered, delivered, status) in enumerate(rows, 1):
            ArrivalRow.objects.create(
                customer_order_no=f"SUM-{index}", part_name=name, order_qty=ordered,
                delivered_qty=delivered, status=status, row_no=index,
            )

    def _summary(self, **params):
        self.client.force_authenticate(self.admin)
        response = self.client.get("/api/material-arrivals/", params)
        self.assertEqual(response.status_code, 200)
        return response.data["data"]["summary"]

    def test_counts_all_rows(self):
        self.assertEqual(self._summary(), {"total": 3, "shortage": 2, "complete": 1, "pending": 1})

    def test_filters_do_not_change_summary(self):
        expected = {"total": 3, "shortage": 2, "complete": 1, "pending": 1}
        self.assertEqual(self._summary(search="完成件"), expected)
        self.assertEqual(self._summary(status="pending"), expected)

    def test_hidden_sample_rows_are_not_counted(self):
        with patch("apps.orders.services.userCanSeeSampleOrders", return_value=False), patch(
            "apps.orders.services.sampleOrderNorms", return_value={"SUM-3"}
        ):
            self.assertEqual(self._summary(), {"total": 2, "shortage": 1, "complete": 1, "pending": 0})


def _file(content, name="来料.xlsx"):
    from django.core.files.uploadedfile import SimpleUploadedFile

    return SimpleUploadedFile(name, content, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
