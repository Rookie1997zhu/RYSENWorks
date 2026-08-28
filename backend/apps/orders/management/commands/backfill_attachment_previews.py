from django.core.management.base import BaseCommand

from apps.orders.models import StageAttachment
from apps.orders.tasks import enqueue_attachment_pdf_conversion, enqueue_pdf_preview_copy


class Command(BaseCommand):
    help = "为存量阶段附件生成 PDF 预览"

    def add_arguments(self, parser):
        parser.add_argument("--attachment-id", type=int, default=None)
        parser.add_argument("--all-pdf", action="store_true")

    def handle(self, *args, **options):
        qs = StageAttachment.objects.all()
        if options["attachment_id"]:
            qs = qs.filter(pk=options["attachment_id"])
        elif options["all_pdf"]:
            qs = qs.filter(original_name__iendswith=".pdf")
        else:
            self.stderr.write("请指定 --attachment-id 或 --all-pdf")
            return

        count = 0
        for attachment in qs.iterator():
            if attachment.original_name.lower().endswith(".pdf"):
                enqueue_pdf_preview_copy(attachment.pk)
            elif attachment.conversion_status in (
                StageAttachment.ConversionStatus.PENDING,
                StageAttachment.ConversionStatus.FAILED,
                StageAttachment.ConversionStatus.NOT_REQUIRED,
            ):
                enqueue_attachment_pdf_conversion(attachment.pk)
            count += 1
        self.stdout.write(self.style.SUCCESS(f"queued {count} attachments"))
