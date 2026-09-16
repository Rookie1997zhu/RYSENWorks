from datetime import date

from django.core.management.base import BaseCommand, CommandError

from apps.notifications.reminder_service import sendDateReminders


class Command(BaseCommand):
    help = "Scan order delivery/milestone dates and create in-app reminder notifications"

    def add_arguments(self, parser):
        parser.add_argument(
            "--date",
            dest="as_of",
            default="",
            help="As-of date YYYY-MM-DD (default: local today)",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Print candidates without writing notifications",
        )

    def handle(self, *args, **options):
        as_of = None
        raw = (options.get("as_of") or "").strip()
        if raw:
            try:
                as_of = date.fromisoformat(raw)
            except ValueError as exc:
                raise CommandError(f"invalid --date: {raw}") from exc

        result = sendDateReminders(today=as_of, dry_run=bool(options.get("dry_run")))
        self.stdout.write(
            self.style.SUCCESS(
                "as_of={as_of} candidates={candidates} created={created} "
                "would_create={would_create} skipped={skipped} dry_run={dry_run}".format(
                    as_of=result.get("as_of"),
                    candidates=result.get("candidates"),
                    created=result.get("created"),
                    would_create=result.get("would_create"),
                    skipped=result.get("skipped_existing"),
                    dry_run=result.get("dry_run"),
                )
            )
        )
        if result.get("dry_run"):
            for item in result.get("items") or []:
                self.stdout.write(
                    f"- {item['kind']} order={item['order_no']} "
                    f"offset={item['offset_days']} {item['summary']}"
                )
