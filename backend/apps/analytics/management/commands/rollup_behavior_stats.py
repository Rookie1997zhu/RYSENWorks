from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.analytics.services import rollupDay


class Command(BaseCommand):
    help = "Re-aggregate behavior events into daily stats for the last N days (idempotent)"

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=7, help="how many past days to rebuild (excludes today)")

    def handle(self, *args, **options):
        days = max(1, options["days"])
        today = timezone.localdate()
        for offset in range(days, 0, -1):
            day = today - timedelta(days=offset)
            rows = rollupDay(day)
            self.stdout.write(f"{day.isoformat()} rows={rows}")
        self.stdout.write(self.style.SUCCESS(f"rolled up {days} day(s)"))
