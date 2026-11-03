from datetime import date
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from django.test import SimpleTestCase, TestCase
from openpyxl import Workbook

from apps.archive.extractors import ExtractError, extractQuoteRowsFromXlsx
from apps.archive.models import ArchiveFile, HistoricalOrder, HistoricalQuote
from apps.archive.services import persistQuoteDrafts


def _writeSampleXlsx(path: Path, *, with_date: bool = True):
    wb = Workbook()
    ws = wb.active
    ws.title = "Quote"
    headers = ["产品名称", "规格型号", "数量", "单价", "币种"]
    if with_date:
        headers.append("报价日期")
    ws.append(headers)
    row = ["Battery Pack", "900mAh", 2000, 10.5, "CNY"]
    if with_date:
        row.append(date(2025, 3, 1))
    ws.append(row)
    ws.append(["Cable", "USB-C", 500, 2.2, "CNY"] + ([date(2025, 3, 2)] if with_date else []))
    wb.save(path)


class QuoteXlsxExtractorTests(SimpleTestCase):
    def test_extract_high_confidence_rows(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.xlsx"
            _writeSampleXlsx(path, with_date=True)
            rows = extractQuoteRowsFromXlsx(path)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0].product_name, "Battery Pack")
        self.assertEqual(rows[0].qty, Decimal("2000"))
        self.assertEqual(rows[0].currency, "CNY")
        self.assertEqual(rows[0].extract_confidence, "high")
        self.assertEqual(rows[0].raw_payload.get("method"), "rules_v1")

    def test_extract_medium_without_date(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.xlsx"
            _writeSampleXlsx(path, with_date=False)
            rows = extractQuoteRowsFromXlsx(path)
        self.assertEqual(rows[0].extract_confidence, "medium")

    def test_reject_non_xlsx(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.xls"
            path.write_text("x", encoding="utf-8")
            with self.assertRaises(ExtractError) as ctx:
                extractQuoteRowsFromXlsx(path)
        self.assertEqual(ctx.exception.code, "UNSUPPORTED_FORMAT")

    def test_currency_from_unit_price_cny_header(self):
        """Dual-currency PI: prefer Unit price (CNY) over Real Price and set currency=CNY."""
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "pi_dual.xlsx"
            wb = Workbook()
            ws = wb.active
            ws.append(
                [
                    "Description",
                    "Q'ty",
                    "Unit price (CNY)",
                    "Total (CNY)",
                    "Remarks/HS CODE",
                    "Real Price",
                    "Real Price Total",
                ]
            )
            ws.append(["Filter Box", 1000, 12.5, 12500, "HS", 2500, 2500000])
            wb.save(path)
            rows = extractQuoteRowsFromXlsx(path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].currency, "CNY")
        self.assertEqual(rows[0].unit_price, Decimal("12.5"))
        self.assertEqual(rows[0].extract_confidence, "medium")
        self.assertIn("CNY", rows[0].raw_payload.get("price_header") or "")

    def test_currency_from_krw_symbol_in_price_cell(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "pi_krw.xlsx"
            wb = Workbook()
            ws = wb.active
            ws.append(["품명", "수량", "단가"])
            ws.append(["샘플", 10, "₩300"])
            wb.save(path)
            rows = extractQuoteRowsFromXlsx(path)
        self.assertEqual(rows[0].currency, "KRW")
        self.assertEqual(rows[0].unit_price, Decimal("300"))

    def test_classic_pi_item_no_does_not_steal_product_name(self):
        """Item No. must not map to product_name; Description wins."""
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "classic_pi.xlsx"
            wb = Workbook()
            ws = wb.active
            ws.append(
                [
                    "Item No.",
                    "Description",
                    "Q'ty\n(PCS)",
                    "Unit price\n(CNY)",
                    "Total\n(CNY)",
                    "Remarks",
                ]
            )
            ws.append([1, "POWER DISTRIBUTION RACK", 100, 25.5, 2550, "note"])
            ws.append([2, "Filter Box", 50, 12, 600, ""])
            wb.save(path)
            rows = extractQuoteRowsFromXlsx(path)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0].product_name, "POWER DISTRIBUTION RACK")
        self.assertEqual(rows[0].unit_price, Decimal("25.5"))
        self.assertEqual(rows[0].currency, "CNY")
        self.assertNotEqual(rows[0].product_name, "1")
        self.assertEqual(rows[1].product_name, "Filter Box")

    def test_screenshot_columns_ignore_sale_real_profit(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "pi_margin.xlsx"
            wb = Workbook()
            ws = wb.active
            ws.append(
                [
                    "Item No.",
                    "Description",
                    "Model",
                    "Note",
                    "Q'ty",
                    "Unit price (CNY)",
                    "Total (CNY)",
                    "Remarks",
                    "SALE",
                    "Real",
                    "Real Total",
                    "Profit",
                    "Total Profit",
                    "Profit Rate",
                ]
            )
            ws.append(
                [
                    1,
                    "",
                    "POWER DISTRIBUTION RACK",
                    "internal",
                    10,
                    100,
                    1000,
                    "",
                    120,
                    80,
                    800,
                    20,
                    200,
                    "20%",
                ]
            )
            wb.save(path)
            rows = extractQuoteRowsFromXlsx(path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].product_name, "POWER DISTRIBUTION RACK")
        self.assertEqual(rows[0].unit_price, Decimal("100"))
        self.assertEqual(rows[0].currency, "CNY")
        self.assertEqual(rows[0].raw_payload.get("header_labels", {}).get("unit_price"), "Unit price (CNY)")

    def test_only_real_price_incomplete(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "cost_only.xlsx"
            wb = Workbook()
            ws = wb.active
            ws.append(["Item No.", "Description", "Qty", "Real Price", "Remarks"])
            ws.append([1, "Filter Box", 100, 2500, ""])
            wb.save(path)
            with self.assertRaises(ExtractError) as ctx:
                extractQuoteRowsFromXlsx(path)
        self.assertEqual(ctx.exception.code, "QUOTE_COLUMNS_INCOMPLETE")

    def test_price_cny_preferred_over_real_price(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "price_cny.xlsx"
            wb = Workbook()
            ws = wb.active
            ws.append(
                [
                    "Item No.",
                    "Description",
                    "Qty",
                    "price\n(CNY)",
                    "Total Price",
                    "Remarks",
                    "Real Price",
                    "Benefit",
                    "Percentage",
                ]
            )
            ws.append([1, "Heater Module", 20, 88.5, 1770, "", 50, 38.5, "77%"])
            wb.save(path)
            rows = extractQuoteRowsFromXlsx(path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].product_name, "Heater Module")
        self.assertEqual(rows[0].unit_price, Decimal("88.5"))
        self.assertEqual(rows[0].currency, "CNY")


class PersistQuoteDraftsTests(TestCase):
    def test_replace_pending_keep_approved(self):
        order = HistoricalOrder.objects.create(
            customer_folder="001 HELLOMISTERLEE",
            order_folder="RY-TEST",
            order_code="RY-TEST",
            batch_id="batch1",
        )
        archive_file = ArchiveFile.objects.create(
            historical_order=order,
            oss_key="archive/001/test.xlsx",
            original_path="001/test.xlsx",
            role=ArchiveFile.Role.PRIMARY_QUOTE,
            upload_status=ArchiveFile.UploadStatus.UPLOADED,
        )
        approved = HistoricalQuote.objects.create(
            historical_order=order,
            source_file=archive_file,
            product_name="Keep",
            qty=Decimal("1"),
            currency="CNY",
            unit_price=Decimal("1"),
            extract_confidence="high",
            review_status=HistoricalQuote.ReviewStatus.APPROVED,
        )
        HistoricalQuote.objects.create(
            historical_order=order,
            source_file=archive_file,
            product_name="OldPending",
            qty=Decimal("1"),
            currency="CNY",
            unit_price=Decimal("1"),
            extract_confidence="low",
            review_status=HistoricalQuote.ReviewStatus.PENDING,
        )

        from apps.archive.extractors.quote_xlsx import QuoteRowDraft

        drafts = [
            QuoteRowDraft(
                product_name="New",
                qty=Decimal("3"),
                currency="CNY",
                unit_price=Decimal("9"),
                extract_confidence="medium",
                raw_payload={"method": "rules_v1"},
            )
        ]
        created = persistQuoteDrafts(archive_file, drafts)
        self.assertEqual(len(created), 1)
        self.assertTrue(HistoricalQuote.objects.filter(pk=approved.pk).exists())
        self.assertFalse(HistoricalQuote.objects.filter(product_name="OldPending").exists())
        archive_file.refresh_from_db()
        self.assertEqual(archive_file.parse_status, ArchiveFile.ParseStatus.EXTRACTED)
