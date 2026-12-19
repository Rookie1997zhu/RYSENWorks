import io
from datetime import datetime
from decimal import Decimal

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from openpyxl import load_workbook
from PIL import Image

from .models import OrderLedger, Payment
from .tests_base import AccountingTestCase

URL = "/api/accounting/ledger/export/"


class LedgerExportTests(AccountingTestCase):
    def _order(self, no, amount="100", paid=None, note="", **kw):
        order = self.makeOrder(no, **kw)
        OrderLedger.objects.create(order=order, amount_override=Decimal(amount), note=note)
        if paid:
            Payment.objects.create(order=order, amount=Decimal(paid), paid_on=datetime(2026, 4, 1).date())
        return order

    def _export(self, orders, lang="zh"):
        res = self.client.post(
            URL,
            {"year_from": 2026, "year_to": 2026, "order_ids": [o.id for o in orders], "lang": lang},
            format="json",
        )
        self.assertEqual(res.status_code, 200, getattr(res, "data", None))
        self.assertIn("spreadsheetml", res["Content-Type"])
        return load_workbook(io.BytesIO(res.content)).active

    def _table(self, ws, head="订单编号"):
        start = next(c.row for c in ws["A"] if c.value == head)
        header = [c.value for c in ws[start]]
        return header, [[c.value for c in row] for row in ws.iter_rows(min_row=start + 1)]

    def test_rows_follow_requested_order_with_subtotal_and_total(self):
        a = self._order("A-1", "100", "40")
        b = self._order("A-2", "200")
        self._order("A-3", "999")
        header, body = self._table(self._export([b, a]))
        self.assertEqual(header[:3], ["订单编号", "下单日期", "客户名称"])
        self.assertEqual([r[0] for r in body[:2]], ["A-2", "A-1"])
        col = header.index
        self.assertEqual(body[1][col("订单金额")], 100)
        self.assertEqual(body[1][col("已付金额")], 40)
        self.assertEqual(body[1][col("未付金额")], 60)
        self.assertEqual(body[1][col("付款状态")], "部分付款")
        self.assertIn("小计", body[2][0])
        self.assertEqual(body[2][col("订单金额")], 300)
        self.assertIn("合计", body[3][0])
        self.assertEqual(body[3][col("未付金额")], 260)
        self.assertNotIn("A-3", [r[0] for r in body])

    def test_text_starting_with_equals_is_not_a_formula(self):
        order = self._order("F-1", note="=1+1")
        ws = self._export([order])
        cell = next(c for row in ws.iter_rows() for c in row if c.value == "=1+1")
        self.assertEqual(cell.data_type, "s")

    def test_thumbnail_is_embedded_and_header_is_styled(self):
        order = self.makeOrder("P-1")
        buf = io.BytesIO()
        Image.new("RGB", (480, 360), (10, 90, 80)).save(buf, format="JPEG")
        name = default_storage.save(f"rich_files/{order.pk}/a_cover.jpg", ContentFile(buf.getvalue()))
        order.cover_thumb = f"/media/{name}"
        order.save(update_fields=["cover_thumb"])
        ws = self._export([order])
        self.assertEqual(len(ws._images), 1)
        head = next(c for c in ws["A"] if c.value == "订单编号")
        self.assertTrue(head.font.bold)
        self.assertEqual(head.fill.fill_type, "solid")
        self.assertEqual(ws.freeze_panes, f"B{head.row + 1}")

    def test_korean_headers(self):
        order = self._order("K-1")
        header, _ = self._table(self._export([order], lang="ko"), head="주문번호")
        self.assertIn("미수 금액", header)

    def test_admin_only(self):
        self.client.force_authenticate(self.buyer)
        res = self.client.post(URL, {"year_from": 2026, "year_to": 2026, "order_ids": [1]}, format="json")
        self.assertEqual(res.status_code, 403)
