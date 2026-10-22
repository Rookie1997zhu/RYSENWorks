from django.core.management.base import BaseCommand, CommandError

from apps.hs_codes.services import HsImportError
from apps.hs_vectors.services import HsAiError, rebuild_hs_vectors


class Command(BaseCommand):
    help = "按主库当前 HS 快照重建向量库"

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        try:
            summary = rebuild_hs_vectors(dry_run=options["dry_run"])
        except (HsAiError, HsImportError) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(
            f"编码 {summary['count']}，平均文本长度 {summary['average_length']}，预计批次 {summary['batches']}"
        )
        if options["dry_run"]:
            self.stdout.write("dry-run：未调用向量接口")
            return
        self.stdout.write(f"已切换当前批次 {summary['batch_id']}")
