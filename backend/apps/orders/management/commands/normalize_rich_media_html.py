from django.core.management.base import BaseCommand
from django.db.models import Q

from apps.orders.models import Order, StageComment
from apps.orders.rich_media_urls import normalizeRichMediaHtml


def _needsNormalize(html: str) -> bool:
    text = html or ""
    if not text:
        return False
    lowered = text.lower()
    if "ossaccesskeyid=" in lowered or "signature=" in lowered:
        return True
    if "aliyuncs.com" in lowered and "rich_files" in lowered:
        return True
    if "is-resizable-selected" in lowered:
        return True
    return False


class Command(BaseCommand):
    help = (
        "Normalize order image_html and comment content: strip OSS signed query params "
        "and persist stable /media/rich_files/... paths"
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Only report what would be updated",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        order_qs = Order.objects.exclude(image_html="").filter(
            Q(image_html__icontains="OSSAccessKeyId")
            | Q(image_html__icontains="aliyuncs.com")
            | Q(image_html__icontains="is-resizable-selected")
            | Q(image_html__icontains="Signature=")
        )
        comment_qs = StageComment.objects.exclude(content="").filter(
            Q(content__icontains="OSSAccessKeyId")
            | Q(content__icontains="aliyuncs.com")
            | Q(content__icontains="is-resizable-selected")
            | Q(content__icontains="Signature=")
        )

        updated_orders = 0
        updated_comments = 0

        for order in order_qs.iterator():
            raw = order.image_html or ""
            if not _needsNormalize(raw):
                continue
            normalized = normalizeRichMediaHtml(raw)
            if normalized == raw:
                continue
            self.stdout.write(f"order id={order.pk} order_no={order.order_no}")
            if not dry_run:
                order.image_html = normalized
                order.save(update_fields=["image_html", "updated_at"])
            updated_orders += 1

        for comment in comment_qs.iterator():
            raw = comment.content or ""
            if not _needsNormalize(raw):
                continue
            normalized = normalizeRichMediaHtml(raw)
            if normalized == raw:
                continue
            self.stdout.write(f"comment id={comment.pk} order_id={comment.order_id}")
            if not dry_run:
                comment.content = normalized
                comment.save(update_fields=["content"])
            updated_comments += 1

        mode = "dry-run" if dry_run else "updated"
        self.stdout.write(
            self.style.SUCCESS(
                f"{mode}: orders={updated_orders} comments={updated_comments}"
            )
        )
