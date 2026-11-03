from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.archive.models import HistoricalQuote
from apps.pricing.recall import qualityFilterQ


class Command(BaseCommand):
    help = (
        "Reject HistoricalQuote rows that fail the pricing quality gate "
        "(no valid price/currency/product name — often Order Sheet noise)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Only print counts; do not update rows",
        )
        parser.add_argument(
            "--limit",
            type=int,
            default=0,
            help="Max rows to update (0 = all matching)",
        )

    def handle(self, *args, **options):
        dry_run = bool(options["dry_run"])
        limit = int(options["limit"] or 0)

        junk = (
            HistoricalQuote.objects.exclude(review_status=HistoricalQuote.ReviewStatus.REJECTED)
            .exclude(qualityFilterQ())
            .order_by("id")
        )
        total = junk.count()
        sample = list(junk.values_list("id", "product_name", "currency", "unit_price")[:10])

        self.stdout.write(f"junk_candidates={total} dry_run={dry_run}")
        for row in sample:
            self.stdout.write(f"  sample id={row[0]} name={row[1]!r} currency={row[2]} price={row[3]}")

        if dry_run:
            return

        qs = junk
        if limit > 0:
            ids = list(qs.values_list("id", flat=True)[:limit])
            qs = HistoricalQuote.objects.filter(id__in=ids)

        updated = qs.update(
            review_status=HistoricalQuote.ReviewStatus.REJECTED,
            reviewed_at=timezone.now(),
            review_notes="reject_junk_historical_quotes: failed quality gate",
        )
        self.stdout.write(self.style.SUCCESS(f"rejected={updated}"))
