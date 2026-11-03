from decimal import Decimal

from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from apps.pricing.models import ExchangeRateSnapshot, PricingCategory, PricingRule, PricingRuleVersion
from apps.pricing.services import PricingError, calculateFormula, matchEffectiveRuleVersion, publishRule


class FormulaMathTests(SimpleTestCase):
    def test_formula_shape_without_db(self):
        cost = Decimal("100")
        markup = Decimal("0.50")
        fx = Decimal("205")
        expected = (cost * (Decimal("1") + markup) * fx).quantize(Decimal("0.01"))
        self.assertEqual(expected, Decimal("30750.00"))


class PricingMatchTests(TestCase):
    def setUp(self):
        self.fx = ExchangeRateSnapshot.objects.create(
            pair=ExchangeRateSnapshot.Pair.CNY_KRW,
            rate=Decimal("205"),
            source=ExchangeRateSnapshot.Source.MANUAL,
            captured_at=timezone.now(),
            is_active=True,
        )

    def _publish(self, *, name, category, rate, priority=100):
        rule = PricingRule.objects.create(name=name, category=category, lifecycle=PricingRule.Lifecycle.DRAFT)
        PricingRuleVersion.objects.create(
            rule=rule,
            version=1,
            markup_rate=rate,
            priority=priority,
            is_published=False,
        )
        return publishRule(rule, change_reason="test")

    def test_pcb_not_stack_general_bom(self):
        self._publish(name="BOM", category=PricingCategory.GENERAL_BOM, rate=Decimal("0.38"))
        self._publish(name="PCB", category=PricingCategory.PCB, rate=Decimal("0.50"))
        result = calculateFormula(cost_cny=Decimal("100"), category=PricingCategory.PCB)
        self.assertEqual(result.markup_rate, Decimal("0.50"))
        self.assertEqual(result.formula_krw, Decimal("30750.00"))

    def test_missing_fx(self):
        ExchangeRateSnapshot.objects.all().update(is_active=False)
        self._publish(name="BOM", category=PricingCategory.GENERAL_BOM, rate=Decimal("0.38"))
        with self.assertRaises(PricingError) as ctx:
            calculateFormula(cost_cny=Decimal("10"), category=PricingCategory.GENERAL_BOM)
        self.assertEqual(ctx.exception.code, "PRICING_FX_MISSING")

    def test_rule_conflict(self):
        self._publish(name="A", category=PricingCategory.PVC, rate=Decimal("0.35"), priority=10)
        self._publish(name="B", category=PricingCategory.PVC, rate=Decimal("0.35"), priority=10)
        with self.assertRaises(PricingError) as ctx:
            matchEffectiveRuleVersion(category=PricingCategory.PVC)
        self.assertEqual(ctx.exception.code, "PRICING_RULE_CONFLICT")

    def test_publish_keeps_old_version_immutable(self):
        ver1 = self._publish(name="BOM", category=PricingCategory.GENERAL_BOM, rate=Decimal("0.38"))
        rule = ver1.rule
        PricingRuleVersion.objects.create(
            rule=rule,
            version=2,
            markup_rate=Decimal("0.40"),
            priority=100,
            is_published=False,
            change_reason="bump",
        )
        ver2 = publishRule(rule, change_reason="bump publish")
        ver1.refresh_from_db()
        self.assertEqual(ver1.markup_rate, Decimal("0.38"))
        self.assertTrue(ver1.is_published)
        self.assertEqual(ver2.markup_rate, Decimal("0.40"))
        self.assertEqual(rule.current_version_id, ver2.id)
