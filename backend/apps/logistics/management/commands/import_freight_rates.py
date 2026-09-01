from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.logistics.models import FreightRate

DEFAULT_JSON = Path(__file__).resolve().parents[2] / "data" / "freight_rates.json"


class Command(BaseCommand):
    help = "Import air freight rates (collect KRW / prepaid CNY) from JSON or xlsx"

    def add_arguments(self, parser):
        parser.add_argument(
            "--json",
            dest="json_path",
            default=str(DEFAULT_JSON),
            help="Path to freight_rates.json",
        )
        parser.add_argument(
            "--xlsx",
            dest="xlsx_path",
            default="",
            help="Optional path to HAEJOO workbook; reads sheet '7. 요금표'",
        )
        parser.add_argument(
            "--replace",
            action="store_true",
            help="Delete existing air rates before import",
        )

    def handle(self, *args, **options):
        rows = []
        xlsx_path = (options.get("xlsx_path") or "").strip()
        if xlsx_path:
            rows = self._fromXlsx(xlsx_path)
        else:
            rows = self._fromJson(options["json_path"])
        if not rows:
            raise CommandError("No rates to import")

        with transaction.atomic():
            if options["replace"]:
                FreightRate.objects.filter(
                    transport_mode=FreightRate.TransportMode.AIR
                ).delete()
            created = 0
            for row in rows:
                _, was_created = FreightRate.objects.update_or_create(
                    transport_mode=row["transport_mode"],
                    payment_type=row["payment_type"],
                    weight_from=row["weight_from"],
                    weight_to=row["weight_to"],
                    defaults={
                        "amount": row["amount"],
                        "currency": row["currency"],
                    },
                )
                if was_created:
                    created += 1
        self.stdout.write(
            self.style.SUCCESS(
                f"Imported {len(rows)} rate rows ({created} created)"
            )
        )

    def _fromJson(self, path: str) -> list[dict]:
        import json

        p = Path(path)
        if not p.is_file():
            raise CommandError(f"JSON not found: {p}")
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise CommandError("freight_rates.json must be a list")
        return data

    def _fromXlsx(self, path: str) -> list[dict]:
        try:
            import openpyxl
        except ImportError as exc:
            raise CommandError("openpyxl is required to read xlsx") from exc
        p = Path(path)
        if not p.is_file():
            raise CommandError(f"xlsx not found: {p}")
        wb = openpyxl.load_workbook(p, data_only=True)
        sheet_name = "7. 요금표"
        if sheet_name not in wb.sheetnames:
            raise CommandError(f"Sheet {sheet_name!r} not found")
        ws = wb[sheet_name]
        rows = []
        for r in range(3, 200):
            wt = ws.cell(r, 2).value
            if wt is None:
                break
            rows.append(
                {
                    "transport_mode": "air",
                    "payment_type": "collect",
                    "weight_from": float(ws.cell(r, 1).value),
                    "weight_to": float(wt),
                    "amount": float(ws.cell(r, 3).value),
                    "currency": "KRW",
                }
            )
            rows.append(
                {
                    "transport_mode": "air",
                    "payment_type": "prepaid",
                    "weight_from": float(ws.cell(r, 5).value),
                    "weight_to": float(ws.cell(r, 6).value),
                    "amount": float(ws.cell(r, 7).value),
                    "currency": "CNY",
                }
            )
        return rows
