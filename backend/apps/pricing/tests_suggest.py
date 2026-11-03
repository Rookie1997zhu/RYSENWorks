import json
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from apps.archive.models import HistoricalOrder, HistoricalQuote
from apps.catalog.models import Customer
from apps.pricing.models import ExchangeRateSnapshot, PricingCategory, PricingRule, PricingRuleVersion
from apps.pricing.recall import desensitizeCandidate, eligibleHistoricalQuotesQs, recallHistoricalQuotes
from apps.pricing.services import publishRule
from apps.pricing.suggest import suggestQuoteDraft


class SuggestRecallTests(TestCase):
    def setUp(self):
        self.customer_a = Customer.objects.create(name="Alpha Co")
        self.customer_b = Customer.objects.create(name="Beta Co")
        self.order_a = HistoricalOrder.objects.create(
            customer_folder="Alpha",
            customer_name="Alpha Co",
            customer=self.customer_a,
            order_code="OA-1",
            order_folder="OA-1",
            year=2024,
        )
        self.order_b = HistoricalOrder.objects.create(
            customer_folder="Beta",
            customer_name="Beta Co",
            customer=self.customer_b,
            order_code="OB-1",
            order_folder="OB-1",
            year=2024,
        )
        self.approved = HistoricalQuote.objects.create(
            historical_order=self.order_a,
            product_name="PCB 主板控制板",
            spec_summary="FR4 1.6mm",
            qty=Decimal("100"),
            currency=HistoricalQuote.Currency.KRW,
            unit_price=Decimal("12000"),
            quote_date=timezone.localdate(),
            extract_confidence=HistoricalQuote.ExtractConfidence.HIGH,
            review_status=HistoricalQuote.ReviewStatus.APPROVED,
        )
        self.pending_ok = HistoricalQuote.objects.create(
            historical_order=self.order_b,
            product_name="PCB 主板",
            spec_summary="FR4",
            qty=Decimal("110"),
            currency=HistoricalQuote.Currency.KRW,
            unit_price=Decimal("13000"),
            quote_date=timezone.localdate(),
            extract_confidence=HistoricalQuote.ExtractConfidence.MEDIUM,
            review_status=HistoricalQuote.ReviewStatus.PENDING,
        )
        self.pending_low = HistoricalQuote.objects.create(
            historical_order=self.order_b,
            product_name="PCB 主板",
            spec_summary="FR4",
            qty=Decimal("100"),
            currency=HistoricalQuote.Currency.KRW,
            unit_price=Decimal("999"),
            quote_date=timezone.localdate(),
            extract_confidence=HistoricalQuote.ExtractConfidence.LOW,
            review_status=HistoricalQuote.ReviewStatus.PENDING,
        )
        self.approved_low = HistoricalQuote.objects.create(
            historical_order=self.order_a,
            product_name="PCB 主板 low approved",
            spec_summary="FR4",
            qty=Decimal("100"),
            currency=HistoricalQuote.Currency.KRW,
            unit_price=Decimal("888"),
            quote_date=timezone.localdate(),
            extract_confidence=HistoricalQuote.ExtractConfidence.LOW,
            review_status=HistoricalQuote.ReviewStatus.APPROVED,
        )
        self.junk_name = HistoricalQuote.objects.create(
            historical_order=self.order_a,
            product_name="6",
            spec_summary="",
            qty=Decimal("1"),
            currency=HistoricalQuote.Currency.KRW,
            unit_price=Decimal("10"),
            quote_date=timezone.localdate(),
            extract_confidence=HistoricalQuote.ExtractConfidence.MEDIUM,
            review_status=HistoricalQuote.ReviewStatus.APPROVED,
        )
        self.unknown_currency = HistoricalQuote.objects.create(
            historical_order=self.order_a,
            product_name="PCB unknown fx",
            spec_summary="FR4",
            qty=Decimal("10"),
            currency=HistoricalQuote.Currency.UNKNOWN,
            unit_price=Decimal("10"),
            quote_date=timezone.localdate(),
            extract_confidence=HistoricalQuote.ExtractConfidence.MEDIUM,
            review_status=HistoricalQuote.ReviewStatus.APPROVED,
        )
        ExchangeRateSnapshot.objects.create(
            pair=ExchangeRateSnapshot.Pair.CNY_KRW,
            rate=Decimal("205"),
            source=ExchangeRateSnapshot.Source.MANUAL,
            captured_at=timezone.now(),
            is_active=True,
        )
        rule = PricingRule.objects.create(
            name="PCB",
            category=PricingCategory.PCB,
            lifecycle=PricingRule.Lifecycle.DRAFT,
        )
        PricingRuleVersion.objects.create(
            rule=rule,
            version=1,
            markup_rate=Decimal("0.50"),
            priority=100,
            is_published=False,
        )
        publishRule(rule, change_reason="test")

    def test_pending_low_excluded(self):
        recalled = recallHistoricalQuotes(product_name="PCB 主板", customer_id=self.customer_a.id)
        ids = {item.quote.id for item in recalled}
        self.assertIn(self.approved.id, ids)
        self.assertIn(self.pending_ok.id, ids)
        self.assertNotIn(self.pending_low.id, ids)
        self.assertNotIn(self.approved_low.id, ids)
        self.assertNotIn(self.junk_name.id, ids)
        self.assertNotIn(self.unknown_currency.id, ids)

    def test_approved_low_not_in_eligible_qs(self):
        ids = set(eligibleHistoricalQuotesQs().values_list("id", flat=True))
        self.assertIn(self.approved.id, ids)
        self.assertIn(self.pending_ok.id, ids)
        self.assertNotIn(self.approved_low.id, ids)
        self.assertNotIn(self.junk_name.id, ids)

    def test_alias_token_can_hit(self):
        recalled = recallHistoricalQuotes(product_name="控制板 FR4", customer_id=self.customer_a.id)
        ids = {item.quote.id for item in recalled}
        self.assertIn(self.approved.id, ids)

    def test_diagnostics_on_no_candidates(self):
        result = suggestQuoteDraft(
            product_name="完全不存在的天书产品XYZ999",
            category=PricingCategory.PCB,
            cost_cny=Decimal("100"),
        )
        diag = result.ai["ai_payload"].get("diagnostics") or {}
        self.assertIn("reasons", diag)
        self.assertTrue(diag["reasons"])

    def test_desensitize_hides_customer_fields(self):
        recalled = recallHistoricalQuotes(product_name="PCB 主板", customer_id=self.customer_a.id)
        cross = next(item for item in recalled if item.quote.id == self.pending_ok.id)
        brief = desensitizeCandidate(cross)
        blob = json.dumps(brief, ensure_ascii=False)
        self.assertNotIn("Beta Co", blob)
        self.assertNotIn("OB-1", blob)
        self.assertNotIn("customer_folder", blob)
        self.assertTrue(brief["cross_customer"])
        self.assertTrue(brief["unreviewed_risk"])

    def test_no_candidates_blocked(self):
        result = suggestQuoteDraft(
            product_name="完全不存在的天书产品XYZ999",
            category=PricingCategory.PCB,
            cost_cny=Decimal("100"),
        )
        self.assertEqual(result.ai["ai_status"], "blocked")
        self.assertEqual(result.ai.get("code"), "PRICING_AI_NO_CANDIDATES")
        self.assertIsNone(result.ai["ai_suggested_krw"])
        self.assertIsNotNone(result.formula)

    def test_gemini_mock_ok(self):
        def fake_generate(_prompt):
            return json.dumps(
                {
                    "suggested_krw": 12500,
                    "confidence": "high",
                    "selected_quote_ids": [self.approved.id],
                    "rationale": "同客户历史接近",
                    "risks": [],
                    "missing_info": [],
                }
            )

        result = suggestQuoteDraft(
            product_name="PCB 主板",
            spec_summary="FR4",
            qty=Decimal("100"),
            category=PricingCategory.PCB,
            customer_id=self.customer_a.id,
            cost_cny=Decimal("100"),
            generate=fake_generate,
        )
        self.assertEqual(result.ai["ai_status"], "ok")
        self.assertEqual(result.ai["ai_suggested_krw"], "12500.00")
        self.assertEqual(result.ai["primary_source_quote"], self.approved.id)
        self.assertTrue(result.ai["ai_payload"]["desensitized"])

    def test_gemini_unavailable_fallback(self):
        def boom(_prompt):
            raise RuntimeError("down")

        result = suggestQuoteDraft(
            product_name="PCB 主板",
            category=PricingCategory.PCB,
            cost_cny=Decimal("100"),
            generate=boom,
        )
        self.assertEqual(result.ai["ai_status"], "unavailable")
        self.assertEqual(result.ai.get("code"), "PRICING_AI_UNAVAILABLE")
        self.assertIsNotNone(result.ai["ai_suggested_krw"])
