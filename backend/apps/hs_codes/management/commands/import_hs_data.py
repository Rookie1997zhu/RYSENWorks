from django.core.management.base import BaseCommand, CommandError

from apps.hs_codes.services import HsImportError, import_hs_workbook


class Command(BaseCommand):
    help = "从标准化 HS CODE 工作簿替换当前官方快照"

    def add_arguments(self, parser):
        parser.add_argument("path")
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        try:
            lines = import_hs_workbook(options["path"], dry_run=options["dry_run"])
        except HsImportError as exc:
            raise CommandError(str(exc)) from exc
        except FileNotFoundError as exc:
            raise CommandError(f"找不到文件：{options['path']}") from exc
        for line in lines:
            self.stdout.write(line)
