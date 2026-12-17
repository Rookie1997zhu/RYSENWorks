import logging
import time
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.analytics.services import purgeEventsOlderThan, rollupRecentDays
from apps.analytics.weekly_report import runScheduledWeeklyReport
from apps.console.storage_scan import runScheduledStorageScan
from apps.common.system_settings import reminderConfig
from apps.common.scheduler_state import (
    HEARTBEAT_INTERVAL_SECONDS,
    markSchedulerHeartbeat,
    recordSchedulerJob,
)
from apps.notifications.reminder_service import secondsUntilNextRun, sendDateReminders
from apps.workspace.weather_history import collectWeatherHistory

logger = logging.getLogger(__name__)


def _runAt() -> str:
    try:
        return reminderConfig()["run_at"]
    except Exception:
        logger.exception("scheduler run_at read failed, fallback to settings")
        return getattr(settings, "REMINDER_RUN_AT", "09:00")


def _dailyJobs():
    """Each job runs independently; one failure must not skip the others."""
    return [
        ("date_reminders", sendDateReminders),
        ("analytics_rollup", lambda: rollupRecentDays(7)),
        (
            "analytics_purge",
            lambda: purgeEventsOlderThan(settings.ANALYTICS_EVENT_RETENTION_DAYS),
        ),
        # after rollup so last week's stats are complete
        ("weekly_ai_report", runScheduledWeeklyReport),
        ("storage_scan", runScheduledStorageScan),
        # 每天收集前一天的天气（也会补齐停机期间的缺口），供查询历史和出货影响分析
        ("weather_history", collectWeatherHistory),
    ]


def runDailyJobs() -> dict:
    results = {}
    for name, job in _dailyJobs():
        try:
            result = job()
            recordSchedulerJob(name, True, result)
            results[name] = "ok"
            logger.info("scheduled job finished job=%s result=%s", name, result)
        except Exception as exc:
            recordSchedulerJob(name, False, f"{type(exc).__name__}: {exc}")
            results[name] = "failed"
            logger.exception("scheduled job failed job=%s", name)
    return results


class Command(BaseCommand):
    help = "Long-running process that runs the daily jobs (reminders, analytics rollup/purge) at REMINDER_RUN_AT"

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE(f"daily scheduler started run_at={_runAt()}"))
        logger.info("daily scheduler started run_at=%s", _runAt())
        while True:
            run_at = _runAt()
            wait_seconds = secondsUntilNextRun(run_at=run_at)
            next_at = timezone.localtime() + timedelta(seconds=wait_seconds)
            msg = f"next daily run at {next_at.isoformat()} (sleep {wait_seconds}s)"
            self.stdout.write(msg)
            logger.info(msg)
            if self._sleepWithHeartbeat(next_at, run_at):
                runDailyJobs()

    def _sleepWithHeartbeat(self, next_at, run_at) -> bool:
        """Return True when next_at is reached; False when run_at was changed meanwhile."""
        while True:
            try:
                markSchedulerHeartbeat(next_at)
            except Exception:
                logger.exception("scheduler heartbeat write failed")
            remaining = (next_at - timezone.localtime()).total_seconds()
            if remaining <= 0:
                return True
            time.sleep(min(remaining, HEARTBEAT_INTERVAL_SECONDS))
            current_run_at = _runAt()
            if current_run_at != run_at:
                logger.info("scheduler run_at changed %s -> %s", run_at, current_run_at)
                return False
