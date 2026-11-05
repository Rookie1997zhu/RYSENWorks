from __future__ import annotations

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q

from apps.archive.extractors import ExtractError
from apps.archive.models import ArchiveFile
from apps.archive.services import enqueuePrimaryQuoteExtract, extractPrimaryQuoteFile, resolveOrdersRoot


class Command(BaseCommand):
    help = "Extract HistoricalQuote rows from primary_quote xlsx archive files"

    def add_arguments(self, parser):
        parser.add_argument("--batch", default="", help="Filter HistoricalOrder.batch_id, e.g. batch1")
        parser.add_argument("--confidence", default="", help="Filter order confidence, e.g. high")
        parser.add_argument(
            "--year",
            action="append",
            default=[],
            help="Filter HistoricalOrder.year; repeatable, e.g. --year 2025 --year 2026",
        )
        parser.add_argument("--role", default="primary_quote")
        parser.add_argument("--ext", default="xlsx")
        parser.add_argument("--limit", type=int, default=0)
        parser.add_argument("--file-id", type=int, default=0)
        parser.add_argument("--orders-root", default="", help="Local clean data orders root")
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument("--sync", action="store_true", help="Run inline instead of RQ enqueue")
        parser.add_argument("--enqueue", action="store_true", help="Enqueue to RQ archive queue")
        parser.add_argument(
            "--skip-done",
            action="store_true",
            help="Skip files already extracted or failed (resume full runs)",
        )
        parser.add_argument(
            "--replace-all",
            action="store_true",
            help="Delete all HistoricalQuote rows for each file before insert (including approved)",
        )

    def handle(self, *args, **options):
        role = (options["role"] or "primary_quote").strip()
        if role != ArchiveFile.Role.PRIMARY_QUOTE:
            raise CommandError("本命令仅支持 --role primary_quote")

        ext = (options["ext"] or "xlsx").strip().lower().lstrip(".")
        if ext != "xlsx":
            raise CommandError("本命令仅支持 --ext xlsx")

        orders_root = resolveOrdersRoot(options["orders_root"] or None)
        qs = ArchiveFile.objects.select_related("historical_order").filter(role=ArchiveFile.Role.PRIMARY_QUOTE)

        file_id = int(options["file_id"] or 0)
        if file_id:
            qs = qs.filter(pk=file_id)
        else:
            qs = qs.filter(Q(oss_key__iendswith=".xlsx") | Q(original_path__iendswith=".xlsx"))
            batch = (options["batch"] or "").strip()
            if batch:
                qs = qs.filter(historical_order__batch_id=batch)
            confidence = (options["confidence"] or "").strip()
            if confidence:
                qs = qs.filter(historical_order__confidence=confidence)
            years = [int(y) for y in (options.get("year") or []) if str(y).strip().isdigit()]
            if years:
                qs = qs.filter(historical_order__year__in=years)
            if options.get("skip_done"):
                qs = qs.exclude(
                    parse_status__in=[
                        ArchiveFile.ParseStatus.EXTRACTED,
                        ArchiveFile.ParseStatus.FAILED,
                    ]
                )

        qs = qs.order_by("id")
        limit = int(options["limit"] or 0)
        if limit > 0:
            qs = qs[:limit]

        files = list(qs)
        if not files:
            self.stdout.write(self.style.WARNING("no matching primary_quote xlsx files"))
            return

        dry_run = bool(options["dry_run"])
        do_enqueue = bool(options["enqueue"]) and not dry_run
        sync = bool(options["sync"]) or dry_run or not do_enqueue

        stats = {
            "attempted": 0,
            "ok": 0,
            "failed": 0,
            "enqueued": 0,
            "high": 0,
            "medium": 0,
            "low": 0,
            "errors": {},
        }

        for archive_file in files:
            stats["attempted"] += 1
            if do_enqueue and not sync:
                job_id = enqueuePrimaryQuoteExtract(archive_file.id)
                stats["enqueued"] += 1
                self.stdout.write(f"enqueued file_id={archive_file.id} job={job_id}")
                continue

            try:
                result = extractPrimaryQuoteFile(
                    archive_file,
                    orders_root=orders_root,
                    dry_run=dry_run,
                    replace_all=bool(options.get("replace_all")),
                )
                stats["ok"] += 1
                conf = result.get("confidences") or {}
                stats["high"] += int(conf.get("high") or 0)
                stats["medium"] += int(conf.get("medium") or 0)
                stats["low"] += int(conf.get("low") or 0)
                self.stdout.write(
                    f"ok file_id={archive_file.id} rows={result.get('row_count') or result.get('created')} "
                    f"conf={conf}"
                )
            except ExtractError as exc:
                stats["failed"] += 1
                stats["errors"][exc.code] = stats["errors"].get(exc.code, 0) + 1
                self.stdout.write(self.style.ERROR(f"fail file_id={archive_file.id} {exc.code}: {exc.message}"))
            except Exception as exc:
                stats["failed"] += 1
                stats["errors"]["UNEXPECTED"] = stats["errors"].get("UNEXPECTED", 0) + 1
                self.stdout.write(self.style.ERROR(f"fail file_id={archive_file.id} UNEXPECTED: {exc}"))

        self.stdout.write(
            self.style.SUCCESS(
                "extract_archive_quotes done "
                f"attempted={stats['attempted']} ok={stats['ok']} failed={stats['failed']} "
                f"enqueued={stats['enqueued']} high={stats['high']} medium={stats['medium']} "
                f"low={stats['low']} dry_run={dry_run} orders_root={orders_root}"
            )
        )
        if stats["errors"]:
            top = sorted(stats["errors"].items(), key=lambda x: -x[1])[:10]
            self.stdout.write("error_top=" + ", ".join(f"{k}:{v}" for k, v in top))
