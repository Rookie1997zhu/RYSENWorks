from django.core.management.base import BaseCommand

from apps.orders.cover_thumb import syncOrderCoverThumb
from apps.orders.models import Order


class Command(BaseCommand):
    help = (
        "Backfill Order.cover_thumb from image_html first local rich_files image. "
        "Run in the environment that holds the media (local disk or OSS)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--limit",
            type=int,
            default=0,
            help="Max orders to process (0 = no limit)",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Rebuild even when cover_thumb is already set",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Only report how many would be processed",
        )

    def handle(self, *args, **options):
        limit = int(options["limit"] or 0)
        force = bool(options["force"])
        dry_run = bool(options["dry_run"])

        qs = Order.objects.exclude(image_html="").order_by("id")
        if not force:
            qs = qs.filter(cover_thumb="")
        order_ids = list(qs.values_list("id", flat=True))
        if limit > 0:
            order_ids = order_ids[:limit]

        total = len(order_ids)
        ok_count = 0
        empty_count = 0
        fail_count = 0

        if dry_run:
            self.stdout.write(self.style.WARNING(f"dry-run would process {total} orders"))
            return

        for order_id in order_ids:
            order = Order.objects.get(pk=order_id)
            try:
                thumb = syncOrderCoverThumb(order)
            except Exception as exc:
                fail_count += 1
                self.stderr.write(f"order_id={order_id} failed: {exc}")
                continue
            if thumb:
                ok_count += 1
                self.stdout.write(f"order_id={order_id} cover_thumb={thumb}")
            else:
                empty_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"done total={total} ok={ok_count} empty_or_external={empty_count} fail={fail_count}"
            )
        )
