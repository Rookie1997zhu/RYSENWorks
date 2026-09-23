"""AI weekly usage report. Only aggregated BehaviorDailyStat numbers are sent to the model,
never raw events, user names or business data."""

import json
import logging
import time
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.analytics.models import BehaviorDailyStat, BehaviorWeeklyReport
from apps.analytics.services import OVERVIEW_METRICS, rollupDay

logger = logging.getLogger(__name__)

Dimension = BehaviorDailyStat.Dimension
REPORT_TIMEOUT_SECONDS = 60
TOP_N = 10


class WeeklyReportNotConfigured(Exception):
    pass


def lastCompletedWeekStart(today=None):
    today = today or timezone.localdate()
    return today - timedelta(days=today.weekday() + 7)


def _ensureRolledUp(start, end):
    existing = set(
        BehaviorDailyStat.objects.filter(
            dimension=Dimension.OVERVIEW, date__gte=start, date__lte=end
        ).values_list("date", flat=True)
    )
    day = start
    while day <= end:
        if day not in existing and day < timezone.localdate():
            rollupDay(day)
        day += timedelta(days=1)


def _totals(start, end) -> dict:
    totals = {metric: 0 for metric in OVERVIEW_METRICS}
    stay = [0, 0]
    for row in BehaviorDailyStat.objects.filter(dimension=Dimension.OVERVIEW, date__gte=start, date__lte=end):
        if row.key in totals:
            totals[row.key] += row.count
        if row.key == "page_stay":
            stay[0] += row.duration_sum
            stay[1] += row.duration_count
    totals["avg_stay_ms"] = int(stay[0] / stay[1]) if stay[1] else 0
    return totals


def _top(start, end, dimension, order_field="count") -> list[dict]:
    merged = {}
    for row in BehaviorDailyStat.objects.filter(dimension=dimension, date__gte=start, date__lte=end):
        item = merged.setdefault(row.key, {"key": row.key, "count": 0, "error_count": 0, "duration_sum": 0, "duration_count": 0})
        item["count"] += row.count
        item["error_count"] += row.error_count
        item["duration_sum"] += row.duration_sum
        item["duration_count"] += row.duration_count
    items = []
    for item in merged.values():
        duration_count = item.pop("duration_count")
        duration_sum = item.pop("duration_sum")
        item["avg_duration_ms"] = int(duration_sum / duration_count) if duration_count else 0
        items.append(item)
    items.sort(key=lambda entry: (entry[order_field], entry["count"]), reverse=True)
    return items[:TOP_N]


def buildWeeklySnapshot(week_start) -> dict:
    week_end = week_start + timedelta(days=6)
    prev_start = week_start - timedelta(days=7)
    _ensureRolledUp(prev_start, week_end)
    return {
        "week_start": week_start.isoformat(),
        "week_end": week_end.isoformat(),
        "totals": _totals(week_start, week_end),
        "previous_totals": _totals(prev_start, week_start - timedelta(days=1)),
        "top_pages": _top(week_start, week_end, Dimension.PAGE),
        "top_actions": _top(week_start, week_end, Dimension.ACTION),
        "top_searches": _top(week_start, week_end, Dimension.SEARCH),
        "slow_or_failing_apis": _top(week_start, week_end, Dimension.API, "error_count"),
        "top_errors": _top(week_start, week_end, Dimension.ERROR),
        "rage_clicks": _top(week_start, week_end, Dimension.RAGE_CLICK),
    }


def _prompt(snapshot: dict) -> str:
    return (
        "你是一名企业内部 ERP 系统的产品分析师。下面是该系统上一周的使用统计（JSON，均为聚合数字，"
        "页面以路由模板表示，操作为内部动作代码，接口以 METHOD 路径表示）。\n"
        "请用简体中文写一份给管理员看的周报，要求：\n"
        "1. 开头用 2-3 句话概括本周使用情况，并与上周对比（活跃用户、页面浏览、关键操作）。\n"
        "2. 列出最常用的页面与操作，指出使用明显下降或从未使用的功能。\n"
        "3. 列出需要关注的问题：接口异常与慢请求、前端错误、狂点（用户可能卡住的位置），每条给出可能原因与建议。\n"
        "4. 给出不超过 3 条下周可以落实的改进建议。\n"
        "使用 Markdown 小标题与列表，总长度控制在 600 字以内；数据中没有的内容不要编造。\n\n"
        f"数据：\n{json.dumps(snapshot, ensure_ascii=False)}"
    )


def _callModel(ai_config: dict, prompt: str) -> str:
    from apps.common.gemini_translate import configuredGeminiModel

    model = configuredGeminiModel(ai_config)
    response = model.generate_content(prompt, request_options={"timeout": REPORT_TIMEOUT_SECONDS})
    text = (response.text or "").strip()
    if not text:
        raise RuntimeError("empty response from model")
    return text


def requestWeeklyReport(week_start, user=None) -> BehaviorWeeklyReport:
    """Mark the report as pending (creating it if needed); generation itself runs in the worker."""
    from apps.common.system_settings import aiConfig

    if not aiConfig()["api_key"]:
        raise WeeklyReportNotConfigured("AI API key not configured")
    with transaction.atomic():
        report, _ = BehaviorWeeklyReport.objects.select_for_update().get_or_create(
            week_start=week_start,
            defaults={"week_end": week_start + timedelta(days=6), "created_by": user},
        )
        report.status = BehaviorWeeklyReport.Status.PENDING
        report.error = ""
        if user is not None:
            report.created_by = user
        report.save(update_fields=["status", "error", "created_by", "updated_at"])
    return report


def generateWeeklyReport(report_id: int) -> str:
    from apps.common.system_settings import aiConfig

    report = BehaviorWeeklyReport.objects.get(pk=report_id)
    ai_config = aiConfig()
    report.provider = ai_config["provider"]
    report.model_name = ai_config["model"]
    started = time.perf_counter()
    try:
        if not ai_config["api_key"]:
            raise WeeklyReportNotConfigured("AI API key not configured")
        snapshot = buildWeeklySnapshot(report.week_start)
        report.stats_snapshot = snapshot
        report.summary = _callModel(ai_config, _prompt(snapshot))
        report.status = BehaviorWeeklyReport.Status.DONE
        report.error = ""
        logger.info(
            "weekly report done id=%s week=%s elapsed_ms=%s",
            report.id,
            report.week_start,
            int((time.perf_counter() - started) * 1000),
        )
    except Exception as exc:
        report.status = BehaviorWeeklyReport.Status.FAILED
        report.error = f"{type(exc).__name__}: {exc}"[:500]
        logger.exception("weekly report failed id=%s week=%s", report.id, report.week_start)
    report.save()
    return report.status


def enqueueWeeklyReport(report_id: int) -> None:
    import django_rq

    django_rq.get_queue("notify").enqueue(
        generateWeeklyReport,
        report_id,
        job_timeout=REPORT_TIMEOUT_SECONDS * 3,
        result_ttl=3600,
        failure_ttl=86400,
    )


def runScheduledWeeklyReport(today=None) -> str:
    """Called by the daily scheduler; generates last week's report on the configured weekday."""
    from apps.common.system_settings import aiConfig

    today = today or timezone.localdate()
    config = aiConfig()
    if not config["weekly_report_enabled"]:
        return "skipped: disabled"
    if today.weekday() != int(config["weekly_report_weekday"]):
        return "skipped: not report day"
    if not config["api_key"]:
        logger.warning("weekly report skipped: AI API key not configured")
        return "skipped: no api key"
    week_start = lastCompletedWeekStart(today)
    if BehaviorWeeklyReport.objects.filter(
        week_start=week_start, status=BehaviorWeeklyReport.Status.DONE
    ).exists():
        return "skipped: already generated"
    report = requestWeeklyReport(week_start)
    status = generateWeeklyReport(report.id)
    return f"{week_start.isoformat()} {status}"
