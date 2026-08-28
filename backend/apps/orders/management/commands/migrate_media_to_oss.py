from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand

from apps.common.oss_storage import AliyunOSSStorage, ossConfigured
from apps.inventory.models import StockItem
from apps.orders.models import StageAttachment


class Command(BaseCommand):
    help = "Upload local MEDIA_ROOT files referenced by DB fields onto configured Aliyun OSS"

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Only report what would be uploaded",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        if not ossConfigured():
            self.stderr.write(self.style.ERROR("OSS is not configured (missing env vars)"))
            return
        if not isinstance(default_storage, AliyunOSSStorage):
            self.stderr.write(
                self.style.ERROR("default_storage is not AliyunOSSStorage; set OSS_* and restart")
            )
            return

        uploaded = 0
        skipped = 0
        missing = 0

        fields = []
        for attachment in StageAttachment.objects.all().iterator():
            if attachment.file:
                fields.append(("attachment.file", attachment.file))
            if attachment.preview_pdf:
                fields.append(("attachment.preview_pdf", attachment.preview_pdf))
        for item in StockItem.objects.exclude(image="").exclude(image__isnull=True).iterator():
            if item.image:
                fields.append(("stock.image", item.image))

        from django.conf import settings
        from pathlib import Path

        media_root = Path(settings.MEDIA_ROOT)

        for label, field_file in fields:
            name = field_file.name
            if not name:
                continue
            local_path = media_root / name
            if default_storage.exists(name):
                skipped += 1
                self.stdout.write(f"skip exists: {label} {name}")
                continue
            if not local_path.is_file():
                missing += 1
                self.stdout.write(self.style.WARNING(f"missing local: {label} {name}"))
                continue
            if dry_run:
                uploaded += 1
                self.stdout.write(f"dry-run upload: {label} {name}")
                continue
            with open(local_path, "rb") as fh:
                default_storage.save(name, fh)
            uploaded += 1
            self.stdout.write(self.style.SUCCESS(f"uploaded: {label} {name}"))

        self.stdout.write(
            self.style.SUCCESS(
                f"done dry_run={dry_run} uploaded={uploaded} skipped={skipped} missing={missing}"
            )
        )
