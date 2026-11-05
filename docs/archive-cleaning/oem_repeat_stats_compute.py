#!/usr/bin/env python
"""Compute OEM repeat / feasibility stats → oem_repeat_stats.json (run inside backend container)."""
from __future__ import annotations

import csv
import json
import os
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from apps.archive.extractors.quote_xlsx import deriveOrderProductName  # noqa: E402
from apps.archive.models import HistoricalQuote  # noqa: E402

_TRAIL = re.compile(r"\b(SAMPLE|MOLD|ADD|MASS|SET|PCS|PC|EA|K)\b", re.I)
RECENT_YEARS = {2024, 2025, 2026}
FEE_LINE_TYPES = {"mold", "sample", "jig", "rework", "other_fee"}
GENERIC_FEE_NORMS_RAW = {
    "샘플비용",
    "SAMPLE FEE",
    "SAMPLE COST",
    "SAMPLE CHARGE",
    "SAMPLES FEE",
    "금형비용",
    "MOLD FEE",
    "MOLD COST",
    "MOLD CHARGE",
    "MOULD FEE",
    "MOULD COST",
    "치구비용",
    "JIG FEE",
    "JIG COST",
    "수정비용",
    "REWORK FEE",
    "REWORK COST",
    "기타비용",
    "OTHER FEE",
    "MISC FEE",
}


def normProduct(text: str) -> str:
    t = re.sub(r"\s+", " ", (text or "").strip()).upper()
    parts = t.split()
    while parts and _TRAIL.fullmatch(parts[-1] or ""):
        parts.pop()
    return " ".join(parts).strip()


GENERIC_FEE_NORMS = {normProduct(x) for x in GENERIC_FEE_NORMS_RAW}


def parseYearFromCode(code: str):
    m = re.search(r"-(\d{2})-", code or "")
    if m:
        yy = int(m.group(1))
        return 2000 + yy if yy < 80 else 1900 + yy
    return None


def isGenericFee(matNorm: str, lineType: str) -> bool:
    return matNorm in GENERIC_FEE_NORMS


def rowLabel(q) -> str:
    lt = q.line_type or ""
    return ((q.fee_label if lt in FEE_LINE_TYPES else None) or q.product_name or "").strip()


def loadUniverse(csvDir: Path):
    universe = []
    for p in sorted(csvDir.glob("batch*.csv")):
        if "candidates" in p.name:
            continue
        with p.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                code = (row.get("order_code") or "").strip()
                if not code:
                    continue
                folder = (row.get("order_folder") or "").strip()
                pn = deriveOrderProductName(folder, code)
                y = int(row["year"]) if str(row.get("year") or "").isdigit() else parseYearFromCode(code)
                universe.append(
                    {
                        "order_code": code,
                        "customer_key": (row.get("customer_folder") or row.get("customer_name") or "").strip(),
                        "product_norm": normProduct(pn),
                        "year_n": y,
                        "product_raw": pn,
                    }
                )
    return universe


def sliceStats(universe, label: str):
    byProd = defaultdict(list)
    for o in universe:
        if o["product_norm"]:
            byProd[o["product_norm"]].append(o)
    multi = {k: v for k, v in byProd.items() if len(v) >= 2}
    intervals = []
    for _prod, lst in multi.items():
        lstSorted = sorted(lst, key=lambda x: (x["year_n"] or 9999, x["order_code"]))
        for i in range(1, len(lstSorted)):
            y0, y1 = lstSorted[i - 1]["year_n"], lstSorted[i]["year_n"]
            if y0 and y1:
                intervals.append(y1 - y0)
    custProd = defaultdict(set)
    custProdList = defaultdict(list)
    for o in universe:
        if not o["product_norm"]:
            continue
        key = (o["customer_key"], o["product_norm"])
        custProd[key].add(o["order_code"])
        custProdList[key].append(o)
    repeat = {k: len(v) for k, v in custProd.items() if len(v) >= 2}
    prodCustomers = defaultdict(set)
    for o in universe:
        if o["product_norm"]:
            prodCustomers[o["product_norm"]].add(o["customer_key"])
    cross = {p: cs for p, cs in prodCustomers.items() if len(cs) >= 2}
    years = [o["year_n"] for o in universe if o["year_n"]]
    custCounts = Counter(o["customer_key"] for o in universe)
    return {
        "label": label,
        "order_count": len(universe),
        "year_min": min(years) if years else None,
        "year_max": max(years) if years else None,
        "customers": len(custCounts),
        "top_customers": custCounts.most_common(8),
        "unique_products": len(byProd),
        "products_2plus_orders": len(multi),
        "pct_products_repeat": round(100 * len(multi) / max(len(byProd), 1), 1),
        "orders_in_repeat_products": sum(len(v) for v in multi.values()),
        "interval_pairs": len(intervals),
        "gap_hist": dict(Counter(intervals)),
        "gap0": sum(1 for g in intervals if g == 0),
        "gap1": sum(1 for g in intervals if g == 1),
        "gap2plus": sum(1 for g in intervals if g >= 2),
        "interval_mean": round(statistics.mean(intervals), 2) if intervals else None,
        "interval_median": statistics.median(intervals) if intervals else None,
        "cust_prod_pairs": len(custProd),
        "cust_prod_repeat_pairs": len(repeat),
        "cust_prod_count_dist": dict(sorted(Counter(repeat.values()).items())),
        "max_same_cust_prod_orders": max(repeat.values()) if repeat else 0,
        "products_cross_customer": len(cross),
        "cross_cust_dist": dict(sorted(Counter(len(cs) for cs in cross.values()).items())),
        "max_customers_same_product": max((len(cs) for cs in cross.values()), default=0),
        "top_repeat_products": sorted(
            [
                {
                    "product": k[:55],
                    "orders": len(v),
                    "customers": len({x["customer_key"] for x in v}),
                    "years": sorted({x["year_n"] for x in v if x["year_n"]}),
                }
                for k, v in multi.items()
            ],
            key=lambda x: -x["orders"],
        )[:20],
        "top_cust_prod": sorted(
            [
                {
                    "customer": k[0][:36],
                    "product": k[1][:45],
                    "orders": n,
                    "years": sorted({x["year_n"] for x in custProdList[k] if x["year_n"]}),
                }
                for k, n in repeat.items()
            ],
            key=lambda x: -x["orders"],
        )[:20],
        "top_cross_products": sorted(
            [{"product": p[:55], "customers": len(cs), "customer_list": sorted(cs)} for p, cs in cross.items()],
            key=lambda x: (-x["customers"], x["product"]),
        )[:20],
    }


def materialStats(yearFilter=None):
    matOrders = defaultdict(set)
    matMeta = defaultdict(lambda: {"line_types": set(), "customers": set(), "samples": []})
    quoteCount = 0
    excludedGeneric = 0
    yearHist = Counter()
    for q in HistoricalQuote.objects.select_related("historical_order").iterator():
        order = q.historical_order
        if not order:
            continue
        oy = order.year or parseYearFromCode(order.order_code or "")
        yearHist[oy] += 1
        if yearFilter is not None and (oy not in yearFilter):
            continue
        quoteCount += 1
        lt = q.line_type or ""
        label = rowLabel(q)
        mat = normProduct(label)
        if not mat:
            continue
        if isGenericFee(mat, lt):
            excludedGeneric += 1
            continue
        matOrders[mat].add(order.order_code)
        matMeta[mat]["line_types"].add(lt or "unknown")
        matMeta[mat]["customers"].add((order.customer_folder or "").strip())
        if len(matMeta[mat]["samples"]) < 2:
            matMeta[mat]["samples"].append(label[:36])
    shared = {m: c for m, c in matOrders.items() if len(c) >= 2}
    return {
        "quote_rows": quoteCount,
        "excluded_generic_fee_rows": excludedGeneric,
        "note": "已剔除通用费用标签（如 샘플비용/금형비용/SAMPLE FEE 等）",
        "quote_year_hist_all_db": {str(k): v for k, v in sorted(yearHist.items(), key=lambda x: (x[0] is None, x[0] or 0))},
        "materials_unique": len(matOrders),
        "materials_shared": len(shared),
        "pct_materials_shared": round(100 * len(shared) / max(len(matOrders), 1), 1),
        "shared_mat_order_dist": dict(sorted(Counter(len(c) for c in shared.values()).items())),
        "top_shared_materials": sorted(
            [
                {
                    "material": m[:45],
                    "orders": len(c),
                    "customers": len(matMeta[m]["customers"]),
                    "line_types": sorted(matMeta[m]["line_types"]),
                    "samples": matMeta[m]["samples"],
                }
                for m, c in shared.items()
            ],
            key=lambda x: -x["orders"],
        )[:20],
    }


def earlier(a, b) -> bool:
    ya, yb = a["year_n"], b["year_n"]
    if ya and yb:
        if ya < yb:
            return True
        if ya > yb:
            return False
    return a["order_code"] < b["order_code"]


def feasibility(universeFull, recent):
    byKey = defaultdict(list)
    for o in universeFull:
        if not o["product_norm"]:
            continue
        byKey[(o["customer_key"], o["product_norm"])].append(o)

    orderBuckets = Counter()
    for o in recent:
        if not o["product_norm"]:
            orderBuckets["none"] += 1
            continue
        peers = byKey[(o["customer_key"], o["product_norm"])]
        prior = sum(1 for p in peers if earlier(p, o))
        if prior >= 2:
            orderBuckets["strong"] += 1
        elif prior == 1:
            orderBuckets["weak"] += 1
        else:
            orderBuckets["none"] += 1

    hist = defaultdict(list)
    recentRows = []
    excluded = 0
    for q in HistoricalQuote.objects.select_related("historical_order").iterator():
        order = q.historical_order
        if not order:
            continue
        if q.unit_price is None or q.unit_price <= 0:
            continue
        if q.currency not in ("CNY", "KRW"):
            continue
        oy = order.year or parseYearFromCode(order.order_code or "")
        lt = q.line_type or ""
        label = rowLabel(q)
        mat = normProduct(label)
        if not mat:
            continue
        if isGenericFee(mat, lt):
            excluded += 1
            continue
        cust = (order.customer_folder or order.customer_name or "").strip()
        rec = {"year_n": oy, "order_code": order.order_code, "customer_key": cust, "mat": mat}
        hist[(cust, mat)].append(rec)
        if oy in RECENT_YEARS:
            recentRows.append(rec)

    matBuckets = Counter()
    for r in recentRows:
        peers = hist[(r["customer_key"], r["mat"])]
        prior = sum(1 for p in peers if earlier(p, r) and p["order_code"] != r["order_code"])
        if prior >= 2:
            matBuckets["strong"] += 1
        elif prior == 1:
            matBuckets["weak"] += 1
        else:
            matBuckets["none"] += 1

    def rates(buckets, n):
        s, w, z = buckets.get("strong", 0), buckets.get("weak", 0), buckets.get("none", 0)
        n = n or (s + w + z) or 1
        return {
            "strong": s,
            "weak": w,
            "none": z,
            "n": n,
            "cover_pct": round(100 * (s + w) / n, 1),
            "strong_pct": round(100 * s / n, 1),
            "weak_pct": round(100 * w / n, 1),
            "none_pct": round(100 * z / n, 1),
        }

    def judge(cover, strong):
        if cover >= 40 and strong >= 15:
            return "中高"
        if cover >= 25 or strong >= 10:
            return "中"
        if cover >= 10:
            return "中低"
        return "低"

    orderR = rates(orderBuckets, len(recent))
    matR = rates(matBuckets, len(recentRows))
    return {
        "scope_years": sorted(RECENT_YEARS),
        "note": "历史可召回覆盖/强度代理；材料级已剔除通用费用标签",
        "excluded_generic_fee_quality_rows": excluded,
        "order_level": orderR,
        "material_level": matR,
        "judgment": {
            "order": judge(orderR["cover_pct"], orderR["strong_pct"]),
            "material": judge(matR["cover_pct"], matR["strong_pct"]),
            "overall": judge(
                (orderR["cover_pct"] + matR["cover_pct"]) / 2,
                (orderR["strong_pct"] + matR["strong_pct"]) / 2,
            ),
        },
    }


def main():
    csvDir = Path(os.environ.get("OEM_STATS_CSV_DIR", "/import/clean/index"))
    outPath = Path(os.environ.get("OEM_STATS_OUT", "/app/out/docs/archive-cleaning/oem_repeat_stats.json"))
    universe = loadUniverse(csvDir)
    recent = [o for o in universe if o.get("year_n") in RECENT_YEARS]
    fullS = sliceStats(universe, "full")
    recentS = sliceStats(recent, "recent_3y")
    matFull = materialStats(None)
    matRecent = materialStats(RECENT_YEARS)
    fullS["materials"] = matFull
    recentS["materials"] = matRecent
    feas = feasibility(universe, recent)
    out = {
        "meta": {
            "generated_at": "2026-11-05",
            "order_source": "D:/clean data/index batch1-4.csv",
            "material_source": "ERP HistoricalQuote extracted rows (re-extracted 2017-2024 + prior 2025-2026)",
            "product_norm": "deriveOrderProductName + upper + strip weak trail tokens",
            "recent_years": sorted(RECENT_YEARS),
            "csv_orders": len(universe),
            "recent_orders": len(recent),
            "material_coverage": (
                "HistoricalQuote 已补抽历史 primary_quote；2017–2018 多数旧表格式失败；"
                "通用费用标签已从材料跨单与 Q5 材料级剔除。"
            ),
            "generic_fee_labels_excluded": sorted(GENERIC_FEE_NORMS),
            "quote_year_hist": matFull.get("quote_year_hist_all_db"),
        },
        "full": fullS,
        "recent_3y": recentS,
        "feasibility": feas,
    }
    outPath.parent.mkdir(parents=True, exist_ok=True)
    outPath.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", outPath)
    print("orders", fullS["order_count"], recentS["order_count"])
    print(
        "mat full",
        matFull["quote_rows"],
        matFull["pct_materials_shared"],
        "recent",
        matRecent["quote_rows"],
        matRecent["pct_materials_shared"],
    )
    print("feas", json.dumps(feas, ensure_ascii=False))


if __name__ == "__main__":
    main()
