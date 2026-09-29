import sys

from django.core.management.base import BaseCommand, CommandError

from apps.console.release import reportReleaseJob, touchAgentHeartbeat


class Command(BaseCommand):
    help = "Append a release log chunk and update job status. Log text is read from stdin."

    def add_arguments(self, parser):
        parser.add_argument("--job", type=int, required=True)
        parser.add_argument("--status", choices=["running", "succeeded", "failed"], required=True)
        parser.add_argument("--error-code", default="")
        parser.add_argument("--migrations", default="")
        parser.add_argument("--backup-file", default="")

    def handle(self, *args, **options):
        touchAgentHeartbeat()
        log_text = sys.stdin.read() if sys.stdin is not None else ""
        migrations = [part.strip() for part in (options["migrations"] or "").split(",") if part.strip()]
        job = reportReleaseJob(
            options["job"],
            status=options["status"],
            log_text=log_text,
            error_code=options["error_code"] or "",
            migrations=migrations,
            backup_file=options["backup_file"] or "",
        )
        if job is None:
            raise CommandError(f"release job {options['job']} not found")
        self.stdout.write(f"reported {job.id} {job.status}")
