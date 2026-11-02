from __future__ import annotations

import csv
import mimetypes
import os
from datetime import datetime
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.archive.models import ArchiveFile, HistoricalOrder
from apps.catalog.models import Customer

BATCH_FILES = {
    "batch1": "batch1_hellomisterlee_2025.csv",
    "batch2": "batch2_hellomisterlee_other_years.csv",
    "batch3": "batch3_si_lighting.csv",
    "batch4": "batch4_other_customers.csv",
}

FILE_BATCH_SIZE = 500


def normalizeRelPath(value: str) -> str:
    text = (value or "").strip().replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    return text.lstrip("/")


def parseYear(value: str):
    text = (value or "").strip()
    if text.isdigit():
        return int(text)
    return None


def parseBoolYN(value: str, default: bool = False) -> bool:
    text = (value or "").strip().upper()
    if text in {"Y", "YES", "TRUE", "1"}:
        return True
    if text in {"N", "NO", "FALSE", "0"}:
        return False
    return default


def parseDate(value: str):
    text = (value or "").strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text[:19], fmt).date()
        except ValueError:
            continue
    return None


def splitCostPaths(value: str) -> set[str]:
    parts = []
    for chunk in (value or "").replace("|", ";").split(";"):
        norm = normalizeRelPath(chunk)
        if norm:
            parts.append(norm)
    return set(parts)


def guessMime(path: str) -> str:
    mime, _ = mimetypes.guess_type(path)
    return mime or ""


def relativeFromOrdersRoot(original_path: str, orders_root: Path) -> str:
    text = (original_path or "").strip()
    if not text:
        return ""
    try:
        return normalizeRelPath(str(Path(text).resolve().relative_to(orders_root.resolve())))
    except Exception:
        marker = "/orders/"
        lowered = text.replace("\\", "/")
        idx = lowered.lower().find(marker)
        if idx >= 0:
            return normalizeRelPath(lowered[idx + len(marker) :])
        return normalizeRelPath(text)


def orderKeyFromRelPath(rel_path: str) -> tuple[str, str] | None:
    parts = [p for p in normalizeRelPath(rel_path).split("/") if p]
    if len(parts) < 3:
        return None
    return parts[0], parts[2]


class Command(BaseCommand):
    help = "Import cleaned archive CSV + OSS manifest into HistoricalOrder / ArchiveFile"

    def add_arguments(self, parser):
        parser.add_argument(
            "--csv-dir",
            default="docs/archive-cleaning",
            help="Directory containing batch1-4 CSV files",
        )
        parser.add_argument(
            "--orders-root",
            default=r"D:\clean data\orders",
            help="Local cleaned orders root used to resolve relative paths",
        )
        parser.add_argument(
            "--manifest",
            default=r"D:\clean data\index\oss_upload_manifest.csv",
            help="OSS upload manifest CSV (original_path,oss_key,sha256,size,status)",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Parse and report counts without writing to the database",
        )
        parser.add_argument(
            "--skip-files",
            action="store_true",
            help="Only import HistoricalOrder rows from batch CSVs",
        )

    def handle(self, *args, **options):
        csv_dir = Path(options["csv_dir"])
        orders_root = Path(options["orders_root"])
        manifest_path = Path(options["manifest"])
        dry_run = bool(options["dry_run"])
        skip_files = bool(options["skip_files"])

        if not csv_dir.is_dir():
            raise CommandError(f"csv-dir not found: {csv_dir}")

        customer_by_name = {
            (c.name or "").strip().upper(): c for c in Customer.objects.all() if (c.name or "").strip()
        }

        order_rows = self._loadBatchRows(csv_dir)
        if not order_rows:
            raise CommandError("No batch CSV rows found")

        unmatched_customers: set[str] = set()
        order_upserts = 0
        order_map: dict[tuple[str, str], HistoricalOrder] = {}

        if dry_run:
            for row in order_rows:
                name_key = (row["customer_name"] or "").strip().upper()
                if name_key and name_key not in customer_by_name:
                    unmatched_customers.add(row["customer_name"] or row["customer_folder"])
            self.stdout.write(
                self.style.WARNING(
                    f"[dry-run] would upsert HistoricalOrder={len(order_rows)} "
                    f"unmatched_customers={len(unmatched_customers)}"
                )
            )
        else:
            with transaction.atomic():
                for row in order_rows:
                    customer = None
                    name_key = (row["customer_name"] or "").strip().upper()
                    if name_key:
                        customer = customer_by_name.get(name_key)
                        if customer is None:
                            unmatched_customers.add(row["customer_name"] or row["customer_folder"])

                    obj, _created = HistoricalOrder.objects.update_or_create(
                        customer_folder=row["customer_folder"],
                        order_folder=row["order_folder"],
                        defaults={
                            "customer_name": row["customer_name"],
                            "customer": customer,
                            "year": row["year"],
                            "order_code": row["order_code"],
                            "sibling_group": row["sibling_group"],
                            "flags": row["flags"],
                            "category": row["category"],
                            "confidence": row["confidence"],
                            "cross_customer_ref_ok": row["cross_customer_ref_ok"],
                            "zip_policy": row["zip_policy"],
                            "oss_ready": row["oss_ready"],
                            "primary_quote_path": row["primary_quote_path"],
                            "cost_paths": row["cost_paths"],
                            "reviewer": row["reviewer"],
                            "reviewed_at": row["reviewed_at"],
                            "notes": row["notes"],
                            "batch_id": row["batch_id"],
                            "parse_status": HistoricalOrder.ParseStatus.METADATA_ONLY,
                        },
                    )
                    order_upserts += 1
                    order_map[(obj.customer_folder, obj.order_folder)] = obj

            # Refresh map in case of re-entry / partial runs
            order_map = {
                (o.customer_folder, o.order_folder): o
                for o in HistoricalOrder.objects.all().only(
                    "id",
                    "customer_folder",
                    "order_folder",
                    "customer_id",
                    "primary_quote_path",
                    "cost_paths",
                )
            }

        role_lookup = self._buildRoleLookup(order_rows)

        file_stats = {
            "seen": 0,
            "upserted": 0,
            "uploaded": 0,
            "missing": 0,
            "unlinked": 0,
            "primary_quote": 0,
            "cost": 0,
        }

        if not skip_files:
            if not manifest_path.is_file():
                raise CommandError(f"manifest not found: {manifest_path}")
            file_stats = self._importManifest(
                manifest_path=manifest_path,
                orders_root=orders_root,
                order_map=order_map if not dry_run else {},
                role_lookup=role_lookup,
                dry_run=dry_run,
            )

        self.stdout.write(
            self.style.SUCCESS(
                "archive import done "
                f"orders={order_upserts or len(order_rows)} "
                f"files_seen={file_stats['seen']} "
                f"files_upserted={file_stats['upserted']} "
                f"uploaded={file_stats['uploaded']} "
                f"missing={file_stats['missing']} "
                f"unlinked={file_stats['unlinked']} "
                f"primary_quote={file_stats['primary_quote']} "
                f"cost={file_stats['cost']} "
                f"unmatched_customers={len(unmatched_customers)} "
                f"dry_run={dry_run}"
            )
        )
        if unmatched_customers:
            sample = sorted(unmatched_customers)[:20]
            self.stdout.write("unmatched customer sample: " + ", ".join(sample))

    def _loadBatchRows(self, csv_dir: Path) -> list[dict]:
        rows: list[dict] = []
        for batch_id, filename in BATCH_FILES.items():
            path = csv_dir / filename
            if not path.is_file():
                self.stdout.write(self.style.WARNING(f"skip missing CSV: {path}"))
                continue
            with path.open("r", encoding="utf-8-sig", newline="") as fh:
                reader = csv.DictReader(fh)
                for raw in reader:
                    customer_folder = (raw.get("customer_folder") or "").strip()
                    order_folder = (raw.get("order_folder") or "").strip()
                    if not customer_folder or not order_folder:
                        continue
                    rows.append(
                        {
                            "batch_id": batch_id,
                            "customer_folder": customer_folder,
                            "customer_name": (raw.get("customer_name") or "").strip(),
                            "year": parseYear(raw.get("year") or ""),
                            "order_folder": order_folder,
                            "order_code": (raw.get("order_code") or "").strip(),
                            "sibling_group": (raw.get("sibling_group") or "").strip(),
                            "flags": (raw.get("flags") or "").strip(),
                            "category": (raw.get("category") or "").strip(),
                            "confidence": (raw.get("confidence") or "").strip().lower(),
                            "cross_customer_ref_ok": parseBoolYN(
                                raw.get("cross_customer_ref_ok") or "", default=True
                            ),
                            "zip_policy": (raw.get("zip_policy") or "").strip(),
                            "oss_ready": parseBoolYN(raw.get("oss_ready") or "", default=False),
                            "primary_quote_path": normalizeRelPath(raw.get("primary_quote_path") or ""),
                            "cost_paths": (raw.get("cost_paths") or "").strip(),
                            "reviewer": (raw.get("reviewer") or "").strip(),
                            "reviewed_at": parseDate(raw.get("reviewed_at") or ""),
                            "notes": (raw.get("notes") or "").strip(),
                        }
                    )
        return rows

    def _buildRoleLookup(self, order_rows: list[dict]) -> dict[str, str]:
        """Map normalized relative path -> role."""
        lookup: dict[str, str] = {}
        for row in order_rows:
            primary = row["primary_quote_path"]
            if primary:
                lookup[primary] = ArchiveFile.Role.PRIMARY_QUOTE
            for cost in splitCostPaths(row["cost_paths"]):
                # Do not overwrite primary_quote if paths collide.
                lookup.setdefault(cost, ArchiveFile.Role.COST)
        return lookup

    def _importManifest(
        self,
        *,
        manifest_path: Path,
        orders_root: Path,
        order_map: dict[tuple[str, str], HistoricalOrder],
        role_lookup: dict[str, str],
        dry_run: bool,
    ) -> dict:
        stats = {
            "seen": 0,
            "upserted": 0,
            "uploaded": 0,
            "missing": 0,
            "unlinked": 0,
            "primary_quote": 0,
            "cost": 0,
        }
        buffer: list[ArchiveFile] = []
        existing = {
            item.oss_key: item
            for item in ArchiveFile.objects.all().only(
                "id",
                "oss_key",
                "original_path",
                "sha256",
                "size",
                "mime",
                "upload_status",
                "role",
                "historical_order_id",
                "customer_id",
                "parse_status",
                "review_status",
            )
        }

        def flush(pending: list[ArchiveFile]):
            if dry_run or not pending:
                return
            to_create = []
            to_update = []
            update_fields = [
                "original_path",
                "sha256",
                "size",
                "mime",
                "upload_status",
                "role",
                "historical_order",
                "customer",
                "parse_status",
                "updated_at",
            ]
            for item in pending:
                prev = existing.get(item.oss_key)
                if prev is None:
                    to_create.append(item)
                else:
                    prev.original_path = item.original_path
                    prev.sha256 = item.sha256
                    prev.size = item.size
                    prev.mime = item.mime
                    prev.upload_status = item.upload_status
                    prev.role = item.role
                    prev.historical_order_id = item.historical_order_id
                    prev.customer_id = item.customer_id
                    prev.parse_status = item.parse_status
                    to_update.append(prev)
            if to_create:
                ArchiveFile.objects.bulk_create(to_create, batch_size=FILE_BATCH_SIZE)
                for created in to_create:
                    existing[created.oss_key] = created
            if to_update:
                ArchiveFile.objects.bulk_update(to_update, update_fields, batch_size=FILE_BATCH_SIZE)
            stats["upserted"] += len(to_create) + len(to_update)

        with manifest_path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            for raw in reader:
                oss_key = normalizeRelPath(raw.get("oss_key") or "")
                if not oss_key:
                    continue
                if not oss_key.startswith("archive/"):
                    oss_key = f"archive/{oss_key.lstrip('/')}"

                stats["seen"] += 1
                status_raw = (raw.get("status") or "").strip().lower()
                upload_status = (
                    ArchiveFile.UploadStatus.UPLOADED
                    if status_raw in {"uploaded", "ok", "success", "y"}
                    else ArchiveFile.UploadStatus.MISSING
                )
                if upload_status == ArchiveFile.UploadStatus.UPLOADED:
                    stats["uploaded"] += 1
                else:
                    stats["missing"] += 1

                original_path = (raw.get("original_path") or "").strip()
                rel = relativeFromOrdersRoot(original_path, orders_root)
                if not rel and oss_key.startswith("archive/"):
                    rel = oss_key[len("archive/") :]

                order = None
                key = orderKeyFromRelPath(rel)
                if key and not dry_run:
                    order = order_map.get(key)
                if order is None:
                    stats["unlinked"] += 1

                role = role_lookup.get(rel, ArchiveFile.Role.OTHER)
                if role == ArchiveFile.Role.PRIMARY_QUOTE:
                    stats["primary_quote"] += 1
                elif role == ArchiveFile.Role.COST:
                    stats["cost"] += 1

                size_raw = (raw.get("size") or "").strip()
                try:
                    size = int(size_raw) if size_raw else 0
                except ValueError:
                    size = 0

                buffer.append(
                    ArchiveFile(
                        historical_order=order,
                        customer_id=getattr(order, "customer_id", None),
                        oss_key=oss_key,
                        original_path=rel or original_path,
                        sha256=(raw.get("sha256") or "").strip(),
                        size=size,
                        mime=guessMime(rel or oss_key),
                        upload_status=upload_status,
                        parse_status=ArchiveFile.ParseStatus.METADATA_ONLY,
                        review_status=ArchiveFile.ReviewStatus.UNREVIEWED,
                        role=role,
                    )
                )
                if len(buffer) >= FILE_BATCH_SIZE:
                    flush(buffer)
                    buffer = []

        flush(buffer)
        if dry_run:
            stats["upserted"] = stats["seen"]
        return stats
