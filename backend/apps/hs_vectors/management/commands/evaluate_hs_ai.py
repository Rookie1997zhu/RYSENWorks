import csv

from django.core.management.base import BaseCommand, CommandError

from apps.hs_vectors.services import collect_candidates, hit_stats, recommend_codes


class Command(BaseCommand):
    help = "用 CSV 测评 HS 搜索命中率"

    def add_arguments(self, parser):
        parser.add_argument("csv_path")
        parser.add_argument("--mode", choices=["keyword", "ai", "hybrid", "recommend"], default="hybrid")

    def handle(self, *args, **options):
        cases = []
        with open(options["csv_path"], encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                query = (row.get("query") or "").strip()
                expected = "".join(ch for ch in (row.get("expected_hs_code") or "") if ch.isdigit())
                if query and expected:
                    cases.append((query, expected))
        if not cases:
            raise CommandError("CSV 没有可用的 query, expected_hs_code 行")
        ranked_cases = []
        for query, expected in cases:
            if options["mode"] == "keyword":
                from apps.hs_codes.services import search_codes

                ranked = [row[0] for row in search_codes(query)]
            elif options["mode"] == "recommend":
                result = recommend_codes(query)
                ranked = [item["hs_code"] for item in result["items"]]
            else:
                found = collect_candidates(query)
                if options["mode"] == "ai" and found["mode"] != "ai":
                    ranked = []
                else:
                    ranked = found["codes"]
            ranked_cases.append({"expected": expected, "ranked": ranked})
        stats = hit_stats(ranked_cases)
        self.stdout.write(
            f"样本 {stats['count']}，前3完整 {stats['rates']['top3_code']}，前10完整 {stats['rates']['top10_code']}，"
            f"前3前6位 {stats['rates']['top3_prefix']}，前10前6位 {stats['rates']['top10_prefix']}"
        )
