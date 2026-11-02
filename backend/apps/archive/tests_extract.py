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
