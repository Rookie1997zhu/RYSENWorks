from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.archive.extractors.quote_xlsx import (
    QuoteRowDraft,
    applyQuoteSemantics,
    deriveOrderProductName,
    normalizeFeeLabel,
)
from apps.archive.models import HistoricalOrder, HistoricalQuote


class Command(BaseCommand):
    help = (
        "Backfill HistoricalOrder.product_name and quote line_type/fee_label "
        "without wiping quotes (no xlsx re-extract required)."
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
            help="Max quotes to update (0 = all)",
        )
        parser.add_argument(
            "--orders-only",
            action="store_true",
            help="Only fill empty order.product_name",
        )

    def handle(self, *args, **options):
        dry_run = bool(options["dry_run"])
        limit = int(options["limit"] or 0)
        orders_only = bool(options["orders_only"])

        order_filled = 0
        order_qs = HistoricalOrder.objects.all().order_by("id")
        for order in order_qs.iterator(chunk_size=200):
            if (order.product_name or "").strip():
                continue
            derived = deriveOrderProductName(order.order_folder or "", order.order_code or "")
            if not derived:
                continue
            order_filled += 1
            if not dry_run:
                order.product_name = derived
                order.save(update_fields=["product_name", "updated_at"])

        self.stdout.write(f"orders_product_name_fill={order_filled} dry_run={dry_run}")
        if orders_only:
            return

        qs = (
            HistoricalQuote.objects.select_related("historical_order", "source_file")
            .order_by("id")
        )
        updated = 0
        samples = []
        for quote in qs.iterator(chunk_size=200):
            order = quote.historical_order
            catalog = ""
            if order:
                catalog = (order.product_name or "").strip()
                if not catalog:
                    catalog = deriveOrderProductName(
                        order.order_folder or "", order.order_code or ""
                    )
            context_name = ""
            if order and (order.order_folder or "").strip():
                context_name = order.order_folder

            payload = dict(quote.raw_payload or {})
            cells = dict(payload.get("cells") or {})
            original = normalizeFeeLabel(
                cells.get("product_name") or quote.fee_label or quote.product_name or ""
            )
            if " / " in original:
                maybe_fee = normalizeFeeLabel(original.split(" / ", 1)[-1])
                cells["product_name"] = maybe_fee or original
                payload["cells"] = cells
            elif original:
                cells.setdefault("product_name", original)
                payload["cells"] = cells

            draft = QuoteRowDraft(
                product_name=quote.product_name or "",
                fee_label=quote.fee_label or "",
                line_type=quote.line_type or "",
                spec_summary=quote.spec_summary or "",
                qty=quote.qty,
                currency=quote.currency,
                unit_price=quote.unit_price,
                quote_date=quote.quote_date,
                extract_confidence=quote.extract_confidence,
                raw_payload=payload,
            )
            applyQuoteSemantics(
                [draft],
                order_product_name=catalog,
                context_name=context_name,
            )

            changed = (
                draft.product_name != (quote.product_name or "")
                or draft.fee_label != (quote.fee_label or "")
                or draft.line_type != (quote.line_type or "")
                or draft.spec_summary != (quote.spec_summary or "")
            )
            if not changed:
                continue

            updated += 1
            if len(samples) < 15:
                samples.append(
                    f"  id={quote.id} line_type={draft.line_type!r} "
                    f"product={draft.product_name!r} fee={draft.fee_label!r}"
                )

            if dry_run:
                if limit > 0 and updated >= limit:
                    break
                continue

            new_payload = dict(draft.raw_payload or {})
            new_payload["classified_at"] = timezone.now().isoformat()
            quote.product_name = draft.product_name
            quote.fee_label = draft.fee_label
            quote.line_type = draft.line_type
            quote.spec_summary = draft.spec_summary
            quote.extract_confidence = draft.extract_confidence
            quote.raw_payload = new_payload
            quote.save(
                update_fields=[
                    "product_name",
                    "fee_label",
                    "line_type",
                    "spec_summary",
                    "extract_confidence",
                    "raw_payload",
                    "updated_at",
                ]
            )
            if limit > 0 and updated >= limit:
                break

        for line in samples:
            self.stdout.write(line)
        self.stdout.write(
            self.style.SUCCESS(f"quotes_classified={updated} dry_run={dry_run}")
        )
