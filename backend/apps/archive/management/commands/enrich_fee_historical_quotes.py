from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.archive.extractors.quote_xlsx import (
    QuoteRowDraft,
    cleanQuoteContextName,
    enrichFeeLineDrafts,
    isFeeLineLabel,
    normalizeFeeLabel,
)
from apps.archive.models import HistoricalQuote
from apps.archive.services import resolveFeeContextName


class Command(BaseCommand):
    help = (
        "Re-enrich pending HistoricalQuote fee-variant product names with "
        "order_folder context (no xlsx re-extract)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Only print candidates; do not update rows",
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

        qs = (
            HistoricalQuote.objects.filter(review_status=HistoricalQuote.ReviewStatus.PENDING)
            .select_related("historical_order", "source_file")
            .order_by("id")
        )
        candidates = []
        for quote in qs.iterator(chunk_size=200):
            name = normalizeFeeLabel(quote.product_name)
            if not name or " / " in name:
                continue
            if not isFeeLineLabel(name):
                continue
            candidates.append(quote)

        if limit > 0:
            candidates = candidates[:limit]

        self.stdout.write(f"fee_enrich_candidates={len(candidates)} dry_run={dry_run}")
        for quote in candidates[:15]:
            self.stdout.write(f"  sample id={quote.id} name={quote.product_name!r}")

        if dry_run:
            return

        updated = 0
        for quote in candidates:
            if quote.source_file_id:
                context_name, context_source = resolveFeeContextName(quote.source_file)
            else:
                order = quote.historical_order
                if order and (order.order_folder or "").strip():
                    context_name = cleanQuoteContextName(order.order_folder)
                    context_source = "order_folder"
                elif order and (order.order_code or "").strip():
                    context_name = cleanQuoteContextName(order.order_code)
                    context_source = "order_code"
                else:
                    context_name, context_source = "", "none"

            draft = QuoteRowDraft(
                product_name=quote.product_name or "",
                spec_summary=quote.spec_summary or "",
                qty=quote.qty,
                currency=quote.currency,
                unit_price=quote.unit_price,
                quote_date=quote.quote_date,
                extract_confidence=quote.extract_confidence,
                raw_payload=dict(quote.raw_payload or {}),
            )
            enrichFeeLineDrafts([draft], context_name)
            if not (draft.raw_payload or {}).get("fee_line"):
                continue
            payload = dict(draft.raw_payload or {})
            payload["context_source"] = context_source if context_name else "none"
            payload["fee_enriched_at"] = timezone.now().isoformat()
            quote.product_name = draft.product_name
            quote.spec_summary = draft.spec_summary
            quote.extract_confidence = draft.extract_confidence
            quote.raw_payload = payload
            quote.save(
                update_fields=[
                    "product_name",
                    "spec_summary",
                    "extract_confidence",
                    "raw_payload",
                    "updated_at",
                ]
            )
            updated += 1

        self.stdout.write(self.style.SUCCESS(f"enriched={updated}"))
