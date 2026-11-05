from datetime import date
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from zlib import compress

from django.test import SimpleTestCase, TestCase
from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage

from apps.archive.extractors import ExtractError, extractQuoteRowsFromXlsx
from apps.archive.extractors.quote_xlsx import (
    QuoteRowDraft,
    applyQuoteSemantics,
    classifyLineType,
    deriveOrderProductName,
    enrichFeeLineDrafts,
    isFeeLineLabel,
)
from apps.archive.models import ArchiveFile, HistoricalOrder, HistoricalQuote
from apps.archive.services import persistQuoteDrafts


def _writeSolidPng(path: Path, *, width: int = 32, height: int = 32, pad_bytes: int = 3000) -> Path:
    """Minimal valid RGB PNG, padded so size exceeds IMAGE_MIN_BYTES."""
    import struct

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", _crc(tag + data))

    def _crc(data: bytes) -> int:
        import binascii

        return binascii.crc32(data) & 0xFFFFFFFF

    raw = b"".join(b"\x00" + (b"\xff\x00\x00" * width) for _ in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", compress(raw))
    # tEXt padding to clear 2KB threshold without changing pixels
    png += chunk(b"tEXt", b"pad\x00" + (b"x" * max(pad_bytes, 1)))
    png += chunk(b"IEND", b"")
    path.write_bytes(png)
    return path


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

    def test_bare_unit_price_misterlee_total_infers_cny_from_letterhead(self):
        """Purchase Order(Misterlee)Total + bare Unit Price + Dongguan letterhead → CNY."""
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "RY-DL-HM-26-197.xlsx"
            wb = Workbook()
            ws = wb.active
            ws.title = "Purchase Order(Misterlee)Total"
            ws.append(["DONGGUAN RYSEN ELECTRONIC TECHNOLOGY CO.,LTD"])
            ws.append(["www.hellomisterlee.com"])
            ws.append(["Description", "Q'ty", "Unit Price", "Amount"])
            ws.append(["Filter Box Housing", 500, 18.5, 9250])
            wb.save(path)
            rows = extractQuoteRowsFromXlsx(path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].currency, "CNY")
        self.assertEqual(rows[0].unit_price, Decimal("18.5"))
        self.assertIn(rows[0].extract_confidence, {"medium", "high"})
        self.assertEqual(rows[0].raw_payload.get("detected_currency"), "CNY")
        self.assertEqual(rows[0].raw_payload.get("sheet_currency_default"), "CNY")

    def test_unit_price_usd_header_stores_unknown(self):
        """USD column is detected for diagnostics but stored as UNKNOWN (model boundary)."""
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "pi_usd.xlsx"
            wb = Workbook()
            ws = wb.active
            ws.append(["Description", "Q'ty", "Unit price (USD)"])
            ws.append(["Export Module", 100, 9.9])
            wb.save(path)
            rows = extractQuoteRowsFromXlsx(path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].currency, "UNKNOWN")
        self.assertEqual(rows[0].raw_payload.get("detected_currency"), "USD")
        self.assertEqual(rows[0].unit_price, Decimal("9.9"))

    def test_dual_unit_price_prefers_cny_over_krw(self):
        """CNY > KRW: primary stores CNY; KRW column kept as alt_*."""
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "pi_cny_krw.xlsx"
            wb = Workbook()
            ws = wb.active
            # KRW column first to prove rank beats column order.
            ws.append(
                [
                    "Description",
                    "Q'ty",
                    "Unit price (KRW)",
                    "Unit price (CNY)",
                ]
            )
            ws.append(["Filter Box", 1000, 2500, 12.5])
            wb.save(path)
            rows = extractQuoteRowsFromXlsx(path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].currency, "CNY")
        self.assertEqual(rows[0].unit_price, Decimal("12.5"))
        self.assertIn("CNY", rows[0].raw_payload.get("price_header") or "")
        self.assertIn("KRW", rows[0].raw_payload.get("alt_price_header") or "")
        self.assertEqual(rows[0].raw_payload.get("alt_detected_currency"), "KRW")
        self.assertEqual(rows[0].raw_payload.get("alt_unit_price"), "2500")

    def test_dual_unit_price_prefers_cny_over_usd(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "pi_cny_usd.xlsx"
            wb = Workbook()
            ws = wb.active
            ws.append(
                [
                    "Description",
                    "Q'ty",
                    "Unit price (USD)",
                    "Unit price (CNY)",
                ]
            )
            ws.append(["Export Module", 100, 9.9, 68])
            wb.save(path)
            rows = extractQuoteRowsFromXlsx(path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].currency, "CNY")
        self.assertEqual(rows[0].unit_price, Decimal("68"))
        self.assertEqual(rows[0].raw_payload.get("alt_detected_currency"), "USD")
        self.assertEqual(rows[0].raw_payload.get("alt_unit_price"), "9.9")

    def test_krw_only_unit_price_still_krw(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "pi_krw_only.xlsx"
            wb = Workbook()
            ws = wb.active
            ws.append(["Description", "Q'ty", "Unit price (KRW)"])
            ws.append(["Housing", 50, 1200])
            wb.save(path)
            rows = extractQuoteRowsFromXlsx(path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].currency, "KRW")
        self.assertEqual(rows[0].unit_price, Decimal("1200"))
        self.assertFalse(rows[0].raw_payload.get("alt_price_header"))

    def test_zero_and_negative_unit_price_rows_skipped(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "pi_zero.xlsx"
            wb = Workbook()
            ws = wb.active
            ws.append(["Description", "Q'ty", "Unit price (CNY)"])
            ws.append(["Free Sample Mold", 1, 0])
            ws.append(["Neg Adj", 1, -5])
            ws.append(["Paid Part", 10, 12])
            wb.save(path)
            rows = extractQuoteRowsFromXlsx(path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].product_name, "Paid Part")
        self.assertEqual(rows[0].unit_price, Decimal("12"))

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

    def test_prefers_pi_sheet_over_pcb_bom_sheet(self):
        """UNION-26-003X style: Purchase Order + PCB BOM → must pick PI."""
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "pi_with_bom.xlsx"
            wb = Workbook()
            bom = wb.active
            bom.title = "냉방조끼 MAIN PCB"
            bom.append(
                ["DESCRIPTION", "SPECIFICATION", "QTY", "单价", "REMARK"]
            )
            bom.append(["PIN HEADER", "HEADER_4PIN", 1, 0.2, "J2"])
            bom.append(["PCB", "MAIN PCB FR-4", 1, 0.45, ""])
            bom.append(["Capacitor,Ceramic,Chip", "C1608 100nF", 2, 0.0085, "C2"])

            pi = wb.create_sheet("Purchase Order(Misterlee)")
            pi.append(
                [
                    "Item No.",
                    "Description",
                    "Picture",
                    "Q'ty",
                    "Unit price\n(CNY)",
                    "Total\n(CNY)",
                    "Remarks",
                ]
            )
            pi.append([None, "Model", None, None, None, None, None])
            pi.append(["1-1", "실리콘 금형", None, 1, 6500, 6500, "1x4"])
            pi.append(["1-2", "사출금형", None, 1, 18000, 18000, "1x8"])
            wb.save(path)
            rows = extractQuoteRowsFromXlsx(path)

        self.assertGreaterEqual(len(rows), 1)
        self.assertTrue(
            all("Purchase Order" in (r.raw_payload.get("sheet") or "") for r in rows)
        )
        self.assertTrue(all(r.currency == "CNY" for r in rows))
        names = {r.product_name for r in rows} | {r.fee_label for r in rows}
        self.assertTrue(
            any("금형" in (n or "") for n in names),
            f"expected mold fee rows, got {names}",
        )
        self.assertNotIn("PIN HEADER", names)
        self.assertNotIn("Capacitor,Ceramic,Chip", names)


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


class FeeLineEnrichTests(SimpleTestCase):
    def test_is_fee_line_labels(self):
        self.assertTrue(isFeeLineLabel("금형비용"))
        self.assertTrue(isFeeLineLabel("샘플구매"))
        self.assertTrue(isFeeLineLabel("4차 샘플 수정"))
        self.assertTrue(isFeeLineLabel("게토바시 금형"))
        self.assertFalse(isFeeLineLabel("금형"))
        self.assertFalse(isFeeLineLabel("nRe"))
        self.assertFalse(isFeeLineLabel("SILICON PRODUCT (MUSIC TIGER A)"))

    def test_is_fee_line_variant_residuals(self):
        for label in (
            "금형비용 A",
            "양산금형비용",
            "양산 금형비용",
            "틴케이스 샘플비용",
            "게토바시 금형비용",
            "게토바시",
            "샘플비용 +금형비용",
            "제품비용 (인쇄 있는 것)",
            "KEYRING(KI UNIV) 샘플비용",
            "샘플 및 금형수정비용",
            "압출금형비용",
            "추가 샘플비용",
            "PVC샘플비용 2",
            "샘플비용 목업",
            "개발비용 일생램프",
            "PCB 개발비용 (리모컨+배터리)",
        ):
            self.assertTrue(isFeeLineLabel(label), label)
        self.assertFalse(isFeeLineLabel("게토바시생산"))
        self.assertFalse(isFeeLineLabel("샘플비 합계"))
        self.assertFalse(isFeeLineLabel("Filter Box"))

    def test_enrich_fee_with_context(self):
        drafts = [
            QuoteRowDraft(
                product_name="금형비용",
                qty=Decimal("1"),
                currency="CNY",
                unit_price=Decimal("5500"),
                extract_confidence="medium",
                raw_payload={"row": 19, "cells": {"product_name": "금형비용"}},
            )
        ]
        enrichFeeLineDrafts(drafts, "RY-XX Filter Box")
        self.assertTrue(drafts[0].raw_payload.get("fee_line"))
        self.assertEqual(drafts[0].product_name, "RY-XX Filter Box")
        self.assertEqual(drafts[0].fee_label, "금형비용")
        self.assertEqual(drafts[0].line_type, "mold")
        self.assertEqual(drafts[0].spec_summary, "금형비용")

    def test_enrich_keeps_normal_product_row(self):
        drafts = [
            QuoteRowDraft(
                product_name="Filter Box",
                spec_summary="",
                qty=Decimal("10"),
                currency="CNY",
                unit_price=Decimal("12"),
                extract_confidence="medium",
                raw_payload={"row": 20, "cells": {"product_name": "Filter Box"}},
            )
        ]
        enrichFeeLineDrafts(drafts, "RY-XX Filter Box")
        self.assertFalse(drafts[0].raw_payload.get("fee_line"))
        self.assertEqual(drafts[0].product_name, "Filter Box")
        self.assertEqual(drafts[0].line_type, "product")
        self.assertEqual(drafts[0].fee_label, "")

    def test_product_row_with_fee_word_in_remarks_not_rewritten(self):
        """Remarks noise must not affect product_name (enrich only sees name/spec)."""
        drafts = [
            QuoteRowDraft(
                product_name="SILICON PRODUCT",
                spec_summary="",
                qty=Decimal("1000"),
                currency="CNY",
                unit_price=Decimal("7.6"),
                extract_confidence="medium",
                raw_payload={
                    "row": 21,
                    "cells": {
                        "product_name": "SILICON PRODUCT",
                        "remarks": "제품 5.5RMB\n게토바시 0.6RMB",
                    },
                },
            )
        ]
        enrichFeeLineDrafts(drafts, "MUSIC TIGER AIRPOT CASE")
        self.assertFalse(drafts[0].raw_payload.get("fee_line"))
        self.assertEqual(drafts[0].product_name, "SILICON PRODUCT")
        self.assertEqual(drafts[0].line_type, "product")

    def test_enrich_without_context_keeps_fee_label(self):
        drafts = [
            QuoteRowDraft(
                product_name="샘플구매",
                qty=Decimal("1"),
                currency="CNY",
                unit_price=Decimal("2000"),
                extract_confidence="medium",
                raw_payload={"cells": {"product_name": "샘플구매"}},
            )
        ]
        enrichFeeLineDrafts(drafts, "")
        self.assertTrue(drafts[0].raw_payload.get("fee_line"))
        self.assertEqual(drafts[0].product_name, "샘플구매")
        self.assertEqual(drafts[0].fee_label, "샘플구매")
        self.assertEqual(drafts[0].spec_summary, "샘플구매")


class OrderProductAndLineTypeTests(SimpleTestCase):
    def test_derive_order_product_name_strips_code_and_trail(self):
        name = deriveOrderProductName(
            "RY-DL-UNION-26-008A LIGHT FOR CAR ADD MOLD",
            "RY-DL-UNION-26-008A",
        )
        self.assertEqual(name, "LIGHT FOR CAR")
        name2 = deriveOrderProductName(
            "RY-DL-UNION-26-007A EQTOOL MOLD",
            "RY-DL-UNION-26-007A",
        )
        self.assertEqual(name2, "EQTOOL")

    def test_classify_section_overrides_bare_mold_label(self):
        self.assertEqual(
            classifyLineType("금형", "production", Decimal("1000"), Decimal("14")),
            "production",
        )
        self.assertEqual(
            classifyLineType("금형", "mold", Decimal("1"), Decimal("12000")),
            "mold",
        )
        self.assertEqual(
            classifyLineType("양산", "", Decimal("3030"), Decimal("19")),
            "production",
        )
        # No section: bare 금형 + mass qty => production (backfill heuristic).
        self.assertEqual(
            classifyLineType("금형", "", Decimal("1000"), Decimal("14")),
            "production",
        )
        self.assertEqual(
            classifyLineType("금형", "", Decimal("1"), Decimal("12000")),
            "mold",
        )
        self.assertEqual(classifyLineType("JIG", "mold", Decimal("1"), Decimal("24000")), "jig")

    def test_apply_semantics_union_style_rows(self):
        drafts = [
            QuoteRowDraft(
                product_name="금형",
                qty=Decimal("1"),
                currency="CNY",
                unit_price=Decimal("12000"),
                raw_payload={
                    "section_type": "mold",
                    "cells": {"product_name": "금형"},
                },
            ),
            QuoteRowDraft(
                product_name="양산",
                qty=Decimal("3030"),
                currency="CNY",
                unit_price=Decimal("19"),
                raw_payload={
                    "section_type": "production",
                    "cells": {"product_name": "양산"},
                },
            ),
            QuoteRowDraft(
                product_name="금형",
                qty=Decimal("1000"),
                currency="CNY",
                unit_price=Decimal("14"),
                raw_payload={
                    "section_type": "production",
                    "cells": {"product_name": "금형"},
                },
            ),
            QuoteRowDraft(
                product_name="JIG",
                qty=Decimal("1"),
                currency="CNY",
                unit_price=Decimal("24000"),
                raw_payload={
                    "section_type": "mold",
                    "cells": {"product_name": "JIG"},
                },
            ),
            QuoteRowDraft(
                product_name="CAR IONIZER",
                qty=Decimal("1010"),
                currency="CNY",
                unit_price=Decimal("5.75"),
                raw_payload={"cells": {"product_name": "CAR IONIZER"}},
            ),
        ]
        applyQuoteSemantics(drafts, order_product_name="LIGHT FOR CAR")
        self.assertEqual(drafts[0].line_type, "mold")
        self.assertEqual(drafts[0].product_name, "LIGHT FOR CAR")
        self.assertEqual(drafts[0].fee_label, "금형")
        self.assertEqual(drafts[1].line_type, "production")
        self.assertEqual(drafts[2].line_type, "production")
        self.assertEqual(drafts[2].fee_label, "금형")
        self.assertEqual(drafts[3].line_type, "jig")
        self.assertEqual(drafts[3].fee_label, "JIG")
        self.assertEqual(drafts[4].line_type, "product")
        self.assertEqual(drafts[4].product_name, "CAR IONIZER")
        self.assertEqual(drafts[4].fee_label, "")

    def test_extract_remarks_into_spec_and_section(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "section_pi.xlsx"
            wb = Workbook()
            ws = wb.active
            ws.title = "Purchase Order(Misterlee)"
            ws.append(["Item No.", "Description", "Picture", "Q'ty", "Unit price\n(CNY)", "Remarks"])
            ws.append([None, "Model", None, None, None, None])
            ws.append(["1-1", "금형", None, 1, 12000, "1X4 CAVITY"])
            ws.append(["양산비용", None, None, None, None, None])
            ws.append(["2-1", "양산", None, 3030, 19, "PVC add"])
            wb.save(path)
            rows = extractQuoteRowsFromXlsx(path)
        applyQuoteSemantics(rows, order_product_name="LIGHT FOR CAR")
        by_fee = {r.fee_label or r.product_name: r for r in rows}
        self.assertIn("금형", by_fee)
        self.assertEqual(by_fee["금형"].spec_summary, "1X4 CAVITY")
        self.assertEqual(by_fee["금형"].line_type, "mold")
        self.assertEqual(by_fee["양산"].line_type, "production")
        self.assertEqual(by_fee["양산"].product_name, "LIGHT FOR CAR")


class QuoteImageExtractTests(SimpleTestCase):
    def test_extract_attaches_png_on_data_row(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            png_path = _writeSolidPng(tmp_path / "part.png")
            xlsx_path = tmp_path / "with_image.xlsx"
            wb = Workbook()
            ws = wb.active
            ws.append(["Description", "Picture", "Q'ty", "Unit price (CNY)"])
            ws.append(["Filter Box", "", 10, 12.5])
            img = XLImage(str(png_path))
            # openpyxl uses 0-based anchor; Excel row 2 => anchor row 1
            img.anchor = "B2"
            ws.add_image(img)
            wb.save(xlsx_path)
            rows = extractQuoteRowsFromXlsx(xlsx_path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].product_name, "Filter Box")
        self.assertTrue(rows[0].image_bytes)
        self.assertGreaterEqual(len(rows[0].image_bytes), 2048)
        self.assertEqual(rows[0].image_ext, "png")
        self.assertEqual(rows[0].raw_payload.get("image_anchor_row"), 2)

    def test_tiny_image_skipped(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            tiny = tmp_path / "tiny.png"
            # Valid but tiny PNG under 2KB
            tiny.write_bytes(
                b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
                b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDAT\x08\xd7c\xf8\xcf"
                b"\xc0\x00\x00\x00\x03\x00\x01\x00\x05\xfe\xd4\xef\x00\x00\x00\x00IEND"
                b"\xaeB`\x82"
            )
            xlsx_path = tmp_path / "tiny_image.xlsx"
            wb = Workbook()
            ws = wb.active
            ws.append(["Description", "Q'ty", "Unit price (CNY)"])
            ws.append(["Filter Box", 10, 12.5])
            img = XLImage(str(tiny))
            img.anchor = "A2"
            ws.add_image(img)
            wb.save(xlsx_path)
            rows = extractQuoteRowsFromXlsx(xlsx_path)
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0].image_bytes)

    def test_no_image_file_still_extracts(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "no_image.xlsx"
            _writeSampleXlsx(path, with_date=False)
            rows = extractQuoteRowsFromXlsx(path)
        self.assertEqual(len(rows), 2)
        self.assertIsNone(rows[0].image_bytes)
