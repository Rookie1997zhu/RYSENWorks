from django.core.management.base import BaseCommand

from apps.workspace.weather_history import collectWeatherHistory


class Command(BaseCommand):
    help = "立即收集历史天气（补缺口；库为空时从最早订单那天补到昨天）。每天的定时任务做的是同一件事。"

    def handle(self, *args, **options):
        self.stdout.write(collectWeatherHistory())
