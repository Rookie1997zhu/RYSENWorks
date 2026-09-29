import json

from django.core.management.base import BaseCommand

from apps.console.release import claimNextRelease


class Command(BaseCommand):
    help = "Heartbeat and claim the oldest pending release job. Prints JSON or nothing."

    def handle(self, *args, **options):
        job = claimNextRelease()
        if job is None:
            return
        self.stdout.write(json.dumps({"id": job.id, "target": job.target}))
