from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.pricing.models import PricingCategory, PricingRule, PricingRuleVersion
from apps.pricing.services import publishRule

SEED = [
    {
        "name": "普通 BOM 默认加成",
        "category": PricingCategory.GENERAL_BOM,
        "markup_rate": Decimal("0.38"),
        "notes": "文档建议区间 35%～40%；首版预置取 38%，以后台已发布值为准。",
    },
    {
        "name": "PVC 外协默认加成",
        "category": PricingCategory.PVC,
        "markup_rate": Decimal("0.35"),
        "notes": "不叠加通用 BOM 加成。",
    },
    {
        "name": "PCB 相关默认加成",
        "category": PricingCategory.PCB,
        "markup_rate": Decimal("0.50"),
        "notes": "不叠加通用 BOM 加成。",
    },
]


class Command(BaseCommand):
    help = "Seed default Stage C pricing rules (idempotent by category+name)"

    def add_arguments(self, parser):
        parser.add_argument("--publish", action="store_true", help="Publish seeded rules immediately")

    @transaction.atomic
    def handle(self, *args, **options):
        do_publish = bool(options.get("publish"))
        created = 0
        skipped = 0
        for item in SEED:
            existing = PricingRule.objects.filter(name=item["name"], category=item["category"]).first()
            if existing:
                skipped += 1
                self.stdout.write(f"skip existing rule_id={existing.id} {item['name']}")
                continue
            rule = PricingRule.objects.create(
                name=item["name"],
                category=item["category"],
                lifecycle=PricingRule.Lifecycle.DRAFT,
            )
            PricingRuleVersion.objects.create(
                rule=rule,
                version=1,
                markup_rate=item["markup_rate"],
                cost_basis=PricingRuleVersion.CostBasis.BOM_CNY,
                priority=100,
                notes=item["notes"],
                change_reason="seed",
                is_published=False,
            )
            if do_publish:
                publishRule(rule, change_reason="seed publish")
            created += 1
            self.stdout.write(self.style.SUCCESS(f"created rule {item['name']} rate={item['markup_rate']}"))
        self.stdout.write(
            self.style.SUCCESS(
                f"seed_pricing_rules done created={created} skipped={skipped} publish={do_publish} at={timezone.now().isoformat()}"
            )
        )
