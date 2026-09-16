import logging
import time
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.notifications.reminder_service import secondsUntilNextRun, sendDateReminders

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Long-running process that runs send_date_reminders once per day at REMINDER_RUN_AT"

    def handle(self, *args, **options):
        run_at = getattr(settings, "REMINDER_RUN_AT", "09:00")
        self.stdout.write(self.style.NOTICE(f"daily scheduler started run_at={run_at}"))
        logger.info("daily scheduler started run_at=%s", run_at)
        while True:
            wait_seconds = secondsUntilNextRun(run_at=run_at)
            next_at = timezone.localtime() + timedelta(seconds=wait_seconds)
            msg = f"next reminder run at {next_at.isoformat()} (sleep {wait_seconds}s)"
            self.stdout.write(msg)
            logger.info(msg)
            time.sleep(wait_seconds)
            try:
                result = sendDateReminders()
                logger.info("scheduled reminder finished result=%s", result)
            except Exception:
                logger.exception("scheduled reminder failed")
