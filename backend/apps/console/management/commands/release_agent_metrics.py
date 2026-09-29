import sys

from django.core.management.base import BaseCommand

from apps.console.metrics import storeContainerStats
from apps.console.release import touchAgentHeartbeat


class Command(BaseCommand):
    help = "Store one docker stats snapshot from stdin. Only name, CPU and memory are kept."

    def handle(self, *args, **options):
        touchAgentHeartbeat()
        count = storeContainerStats(sys.stdin.read())
        self.stdout.write(f"stored {count}")
