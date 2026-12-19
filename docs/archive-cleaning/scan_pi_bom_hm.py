# -*- coding: utf-8 -*-
"""Scan HELLOMISTERLEE 2024-2026 for PI/Quotation vs BOM Excel and write HTML stats."""
from __future__ import annotations

import json
import re
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET

ROOTS = [
    Path(r"d:\clean data\orders\001 HELLOMISTERLEE\2024"),
    Path(r"d:\clean data\orders\001 HELLOMISTERLEE\2025"),
    Path(r"d:\clean data\orders\001 HELLOMISTERLEE\2026"),
]
OUT_JSON = Path(__file__).with_name("hm_pi_bom_stats.json")
OUT_HTML = Path(__file__).with_name("hm_pi_bom_stats.html")

SKIP_NAME = re.compile(r"(~\$|\.tmp$)", re.I)
PI_NAME = re.compile(r"(quotation|proforma|形式发票|\bpi\b|报价)", re.I)
BOM_NAME = re.compile(r"\bbom\b", re.I)
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def year_of(path: Path) -> str:
    for part in path.parts:
        if part in {"2024", "2025", "2026"}:
            return part
    return "?"


def order_folder(path: Path) -> str:
    parts = path.parts
    for i, part in enumerate(parts):
        if part in {"2024", "2025", "2026"} and i + 1 < len(parts):
            return parts[i + 1]
    return path.parent.name


def classify(path: Path) -> str | None:
    if SKIP_NAME.search(path.name):
        return None
    if path.suffix.lower() != ".xlsx":
        return None
    low = str(path).lower().replace("/", "\\")
    name = path.name
    is_bom = bool(BOM_NAME.search(name)) or "\\02 bom\\" in low
    is_pi = bool(PI_NAME.search(name))
    # Documents folder: only if filename looks like PI/quotation
    if not is_pi and "\\00 documents\\" in low and not is_bom:
        if re.search(r"(quotation|proforma|pi[\s._-]|形式|报价|invoice)", name, re.I):
            is_pi = True
    if is_bom:
        return "BOM"
    if is_pi:
        return "PI"
    return None


def col_row(ref: str) -> tuple[int, int]:
    m = re.match(r"([A-Z]+)(\d+)", ref.upper())
    if not m:
        return 0, 0
    col = 0
    for ch in m.group(1):
        col = col * 26 + (ord(ch) - 64)
    return col, int(m.group(2))


def read_xlsx_grid(path: Path, max_row: int = 55, max_col: int = 16) -> list[list[str]]:
    """Fast text grid via zip+xml (no images)."""
    grid: dict[tuple[int, int], str] = {}
    try:
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
            strings: list[str] = []
            if "xl/sharedStrings.xml" in names:
                root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                for si in root.findall("m:si", NS):
                    texts = [t.text or "" for t in si.findall(".//m:t", NS)]
                    strings.append("".join(texts))
            sheet_name = None
            for n in names:
                if re.match(r"xl/worksheets/sheet\d+\.xml$", n):
                    sheet_name = n
                    break
            if not sheet_name:
                return []
            root = ET.fromstring(zf.read(sheet_name))
            for c in root.findall(".//m:c", NS):
                ref = c.get("r") or ""
                col, row = col_row(ref)
                if row < 1 or row > max_row or col < 1 or col > max_col:
                    continue
                t = c.get("t")
                v_el = c.find("m:v", NS)
                if v_el is None or v_el.text is None:
                    # inlineStr
                    is_el = c.find("m:is", NS)
                    if is_el is not None:
                        texts = [t.text or "" for t in is_el.findall(".//m:t", NS)]
                        grid[(row, col)] = "".join(texts).strip()
                    continue
                raw = v_el.text
                if t == "s":
                    try:
                        val = strings[int(raw)]
                    except Exception:
                        val = raw
                else:
                    val = raw
                grid[(row, col)] = str(val).strip() if val is not None else ""
    except Exception:
        return []
    if not grid:
        return []
    mr = max(r for r, _ in grid)
    mc = max(c for _, c in grid)
    rows = []
    for r in range(1, mr + 1):
        rows.append([grid.get((r, c), "") for c in range(1, mc + 1)])
    return rows


def sniff(path: Path) -> dict:
    info = {
        "headers_found": [],
        "sample_names": [],
        "sale_price": None,
        "real_cost": None,
        "row_count_est": 0,
        "error": None,
        "kind_guess": None,
    }
    try:
        rows = read_xlsx_grid(path)
    except Exception as e:
        info["error"] = str(e)
        return info
    if not rows:
        info["error"] = "empty_or_unreadable"
        return info
    blob = "\n".join(" | ".join(r) for r in rows).lower()
    if "proforma" in blob or "pi.no" in blob or "messrs" in blob:
        info["kind_guess"] = "PI"
    if "vendor" in blob or "品名" in blob or "sale price" in blob:
        info["kind_guess"] = info["kind_guess"] or "BOM"

    header_keys = [
        ("Item No", "item"),
        ("Description", "description"),
        ("Q'ty", "qty"),
        ("Qty", "qty"),
        ("Unit Price", "unit_price"),
        ("Total Price", "total"),
        ("Remarks", "remarks"),
        ("Picture", "picture"),
        ("Sale", "sale"),
        ("Real", "real"),
        ("品名", "part_name"),
        ("规格", "spec"),
        ("数量", "qty_cn"),
        ("Vendor", "vendor"),
        ("单价", "unit_cn"),
        ("Ref", "ref"),
    ]
    for row in rows:
        joined = " ".join(row)
        low = joined.lower()
        for key, tag in header_keys:
            if key.lower() in low and tag not in info["headers_found"]:
                info["headers_found"].append(tag)

    names = []
    for row in rows[8:]:
        for idx in (1, 2, 0):
            if idx >= len(row):
                continue
            t = re.sub(r"\s+", " ", row[idx]).strip()
            if not (2 < len(t) < 70):
                continue
            if re.match(r"^[\d.]+$", t):
                continue
            low = t.lower()
            if any(
                k in low
                for k in (
                    "pack",
                    "cable",
                    "battery",
                    "pcb",
                    "led",
                    "case",
                    "box",
                    "sticker",
                    "plastic",
                    "usb",
                    "blister",
                    "opp",
                    "eva",
                    "inbox",
                    "resistor",
                    "capacitor",
                    "diode",
                    "switch",
                    "connector",
                    "smt",
                    "fee",
                    "failure",
                )
            ) or re.search(r"[\u4e00-\u9fff]", t):
                names.append(t[:60])
                break
    info["sample_names"] = names[:30]
    info["row_count_est"] = sum(1 for r in rows if any(r))

    def parse_num(s: str):
        try:
            return float(str(s).replace(",", "").replace("￥", "").replace("¥", ""))
        except Exception:
            return None

    for row in rows:
        labels = [c.lower() for c in row]
        joined = " | ".join(labels)
        if "sale price" in joined or (len(row) >= 2 and row[0].lower().strip() in {"sale", "sale price"}):
            for c in row[1:]:
                v = parse_num(c)
                if v is not None and 0 < v < 1_000_000:
                    info["sale_price"] = v
                    break
        if re.search(r"(^|\|)\s*mc\s*(\||$)", joined) or row[0].lower().strip() == "mc":
            for c in row[1:]:
                v = parse_num(c)
                if v is not None and 0 < v < 1_000_000:
                    info["real_cost"] = v
                    break
        # PI Real column often in header row; try footer Total rows later
        if "real" in labels and "sale" in labels:
            # header only
            pass
    # PI line Real often numeric under K — try find "Real" header col then first data
    for ri, row in enumerate(rows):
        for ci, cell in enumerate(row):
            if cell.strip().lower() == "real":
                for rj in range(ri + 1, min(ri + 8, len(rows))):
                    if ci < len(rows[rj]):
                        v = parse_num(rows[rj][ci])
                        if v is not None and 0 < v < 100000 and info["real_cost"] is None:
                            info["real_cost"] = v
                            break
            if cell.strip().lower() in {"sale", "unit price"} and info["sale_price"] is None:
                for rj in range(ri + 1, min(ri + 8, len(rows))):
                    if ci < len(rows[rj]):
                        v = parse_num(rows[rj][ci])
                        if v is not None and 0 < v < 100000:
                            # prefer dedicated Sale Price footer over first unit
                            if cell.strip().lower() == "sale":
                                info["sale_price"] = v
                            break
    return info


def normalize_name(s: str) -> str:
    s = s.lower()
    s = s.replace("batery", "battery")
    s = re.sub(r"[\(\)（）\[\]【】]", " ", s)
    s = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def name_tokens(s: str) -> set[str]:
    return {t for t in normalize_name(s).split() if len(t) >= 2}


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def esc(s) -> str:
    return (
        str(s)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def bar_list(items) -> str:
    if not items:
        return "<p class='muted'>无</p>"
    total = max(c for _, c in items) or 1
    parts = []
    for k, c in items:
        pct = int(100 * c / total)
        parts.append(
            f"<div class='bar-row'><span class='bar-label' title='{esc(k)}'>{esc(k)}</span>"
            f"<span class='bar'><i style='width:{pct}%'></i></span>"
            f"<span class='bar-n'>{c}</span></div>"
        )
    return "".join(parts)


def write_html(summary: dict) -> None:
    rows_pair = []
    for p in summary["pairs"]:
        ov = (
            ", ".join(f"{esc(o['pi'])} ↔ {esc(o['bom'])} ({o['score']})" for o in p["name_overlaps"][:8])
            or "—"
        )
        sale = "✓" if p["sale_match"] is True else ("✗" if p["sale_match"] is False else "—")
        cost = "✓" if p["cost_match"] is True else ("✗" if p["cost_match"] is False else "—")
        rows_pair.append(
            "<tr>"
            f"<td>{esc(p['year'])}</td><td>{esc(p['order'])}</td>"
            f"<td>{esc(p['pi_file'])}</td><td>{esc(p['bom_file'])}</td>"
            f"<td>{p['overlap_count']}</td><td>{ov}</td>"
            f"<td>{sale}<br><small>PI:{esc(p['pi_sale'])} / BOM:{esc(p['bom_sale'])}</small></td>"
            f"<td>{cost}<br><small>PI:{esc(p['pi_real'])} / BOM:{esc(p['bom_real'])}</small></td>"
            "</tr>"
        )

    year_cards = []
    for y, d in summary["by_year"].items():
        year_cards.append(
            f"<div class='card'><h3>{y}</h3>"
            f"<p>订单文件夹：{d['orders']}</p>"
            f"<p>PI：{d['PI']}　BOM：{d['BOM']}</p>"
            f"<p>同时有两者：{d['both']}</p></div>"
        )

    shared = summary["shared_header_concepts"]
    shared_html = (
        "<ul>" + "".join(f"<li><code>{esc(x)}</code></li>" for x in shared) + "</ul>"
        if shared
        else "<p class='muted'>无</p>"
    )

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>HELLOMISTERLEE PI vs BOM 统计分析</title>
<style>
:root {{
  --ink:#1a2332; --muted:#5b6b7c; --line:#d8e0ea; --bg:#f4f7fb; --card:#fff;
  --accent:#0f6e6a; --accent-soft:#d8f3f0;
}}
* {{ box-sizing:border-box; }}
body {{
  margin:0; font-family:"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;
  color:var(--ink); background:linear-gradient(180deg,#eef3f8,var(--bg)); line-height:1.55;
}}
.wrap {{ max-width:1180px; margin:0 auto; padding:32px 20px 64px; }}
h1 {{ font-size:1.75rem; margin:0 0 8px; }}
.sub {{ color:var(--muted); margin-bottom:24px; }}
.grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:12px; margin-bottom:22px; }}
.stat {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:14px 16px; }}
.stat b {{ display:block; font-size:1.55rem; color:var(--accent); }}
.stat span {{ color:var(--muted); font-size:.9rem; }}
.cards {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(200px,1fr)); gap:12px; margin-bottom:22px; }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:14px 16px; }}
.card h3 {{ margin:0 0 8px; }}
section {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:18px 20px; margin-bottom:18px; }}
section h2 {{ margin:0 0 10px; font-size:1.15rem; }}
.muted {{ color:var(--muted); }}
.callout {{ background:#fff8e8; border:1px solid #f0d9a0; border-radius:10px; padding:12px 14px; color:#5c4300; }}
.two {{ display:grid; grid-template-columns:1fr 1fr; gap:16px; }}
.scroll {{ overflow:auto; max-height:540px; border:1px solid var(--line); border-radius:10px; }}
table {{ width:100%; border-collapse:collapse; font-size:.84rem; }}
th,td {{ border-bottom:1px solid var(--line); padding:8px 9px; text-align:left; vertical-align:top; }}
th {{ background:#f0f4f8; position:sticky; top:0; }}
.bar-row {{ display:grid; grid-template-columns:150px 1fr 36px; gap:8px; align-items:center; margin:4px 0; }}
.bar {{ background:#e8eef5; height:10px; border-radius:99px; overflow:hidden; }}
.bar i {{ display:block; height:100%; background:var(--accent); }}
.bar-label {{ font-size:.8rem; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }}
.bar-n {{ font-size:.8rem; color:var(--muted); text-align:right; }}
code {{ background:var(--accent-soft); padding:1px 6px; border-radius:4px; }}
ul {{ margin:6px 0; padding-left:1.15rem; }}
footer {{ color:var(--muted); font-size:.85rem; margin-top:8px; }}
@media (max-width:800px) {{ .two {{ grid-template-columns:1fr; }} }}
</style>
</head>
<body>
<div class="wrap">
  <h1>HELLOMISTERLEE · PI 与 BOM 统计分析</h1>
  <p class="sub">数据范围：001 HELLOMISTERLEE / 2024 · 2025 · 2026。按文件名与目录识别 PI（Quotation/Proforma）与 BOM，并做品名模糊匹配与售价/成本对照。</p>

  <div class="grid">
    <div class="stat"><b>{summary['file_counts']['PI']}</b><span>PI / Quotation 文件</span></div>
    <div class="stat"><b>{summary['file_counts']['BOM']}</b><span>BOM 文件</span></div>
    <div class="stat"><b>{summary['orders_total']}</b><span>涉及订单文件夹</span></div>
    <div class="stat"><b>{summary['orders_with_both']}</b><span>同时有 PI+BOM</span></div>
    <div class="stat"><b>{len(summary['pairs'])}</b><span>PI×BOM 配对</span></div>
    <div class="stat"><b>{summary['pairs_with_name_overlap']}</b><span>有品名重叠的配对</span></div>
  </div>

  <div class="cards">{''.join(year_cards)}</div>

  <section>
    <h2>结论摘要</h2>
    <div class="callout">
      <p><strong>共同点集中在成品层</strong>：同订单下 PI 与 BOM 可对照成品品名、售价（Sale）、成本（Real / mc）。</p>
      <p>仅 PI：{summary['orders_only_pi']}　仅 BOM：{summary['orders_only_bom']}　两者都有：{summary['orders_with_both']}。</p>
      <p>售价可解析且一致：{summary['pairs_sale_match_true']} / {summary['pairs_sale_match_known']}；
         成本可解析且一致：{summary['pairs_cost_match_true']} / {summary['pairs_cost_match_known']}。</p>
      <p>BOM 是零件拆解，PI 是成品报价行，<strong>不能</strong>用 PI 行自动生成完整 BOM；同名配件角色可能不同。</p>
    </div>
  </section>

  <section>
    <h2>共同表头概念</h2>
    <p class="muted">两侧都扫描到的概念标签（不等于字段同名）。</p>
    {shared_html}
    <div class="two">
      <div><h3>PI 表头频次</h3>{bar_list(summary['pi_headers'])}</div>
      <div><h3>BOM 表头频次</h3>{bar_list(summary['bom_headers'])}</div>
    </div>
  </section>

  <section>
    <h2>品名重叠 Top</h2>
    <p class="muted">配对中模糊匹配命中的 PI 侧品名次数。</p>
    {bar_list(summary['top_overlap_names'][:20])}
  </section>

  <section>
    <h2>订单共存</h2>
    <div class="two">
      <div>
        <h3>同时有 PI + BOM（{summary['orders_with_both']}）</h3>
        <ul>{''.join(f'<li>{esc(o)}</li>' for o in summary['both_orders']) or '<li class="muted">无</li>'}</ul>
      </div>
      <div>
        <h3>仅 PI（{summary['orders_only_pi']}）</h3>
        <ul>{''.join(f'<li>{esc(o)}</li>' for o in summary['only_pi_orders']) or '<li class="muted">无</li>'}</ul>
        <h3>仅 BOM（{summary['orders_only_bom']}）</h3>
        <ul>{''.join(f'<li>{esc(o)}</li>' for o in summary['only_bom_orders']) or '<li class="muted">无</li>'}</ul>
      </div>
    </div>
  </section>

  <section>
    <h2>PI × BOM 配对明细</h2>
    <div class="scroll">
      <table>
        <thead>
          <tr>
            <th>年</th><th>订单</th><th>PI 文件</th><th>BOM 文件</th>
            <th>品名重叠</th><th>重叠明细</th><th>售价</th><th>成本</th>
          </tr>
        </thead>
        <tbody>{''.join(rows_pair) or '<tr><td colspan="8">无配对</td></tr>'}</tbody>
      </table>
    </div>
  </section>

  <footer>
    源目录：d:\\clean data\\orders\\001 HELLOMISTERLEE\\{{2024,2025,2026}}　
    解析方式：xlsx zip/xml 抽文本（不读图）。售价/成本依赖页脚或表头关键词，未识别则为 —。
    同伴文件：hm_pi_bom_stats.json
  </footer>
</div>
</body>
</html>
"""
    OUT_HTML.write_text(html, encoding="utf-8")


def main():
    print("scanning...", flush=True)
    files = []
    for root in ROOTS:
        if not root.exists():
            print("missing", root, flush=True)
            continue
        for path in root.rglob("*.xlsx"):
            kind = classify(path)
            if not kind:
                continue
            files.append(
                {
                    "path": path,
                    "kind": kind,
                    "year": year_of(path),
                    "order": order_folder(path),
                }
            )
    print(f"classified PI/BOM files: {len(files)}", flush=True)

    records = []
    for i, f in enumerate(files, 1):
        if i % 10 == 0 or i == len(files):
            print(f"  sniff {i}/{len(files)}", flush=True)
        sn = sniff(f["path"])
        records.append(
            {
                "kind": f["kind"],
                "year": f["year"],
                "order": f["order"],
                "name": f["path"].name,
                "rel": str(f["path"]),
                "sniff": sn,
            }
        )

    by_order = defaultdict(lambda: {"PI": [], "BOM": [], "year": None})
    for r in records:
        by_order[r["order"]]["year"] = r["year"]
        by_order[r["order"]][r["kind"]].append(r)

    both, only_pi, only_bom = [], [], []
    pairs = []
    for order, bucket in sorted(by_order.items(), key=lambda x: (x[1]["year"] or "", x[0])):
        pis, boms = bucket["PI"], bucket["BOM"]
        if pis and boms:
            both.append(order)
        elif pis:
            only_pi.append(order)
        elif boms:
            only_bom.append(order)

        for pi in pis:
            for bom in boms:
                pi_names = pi["sniff"].get("sample_names") or []
                bom_names = bom["sniff"].get("sample_names") or []
                overlaps = []
                used = set()
                for pn in pi_names:
                    pt = name_tokens(pn)
                    pn_n = normalize_name(pn)
                    best = (0.0, None)
                    for bi, bn in enumerate(bom_names):
                        if bi in used:
                            continue
                        bn_n = normalize_name(bn)
                        score = jaccard(pt, name_tokens(bn))
                        if pn_n and bn_n and (pn_n in bn_n or bn_n in pn_n):
                            score = max(score, 0.7)
                        if score > best[0]:
                            best = (score, bi)
                    if best[1] is not None and best[0] >= 0.35:
                        used.add(best[1])
                        overlaps.append(
                            {
                                "pi": pn[:50],
                                "bom": bom_names[best[1]][:50],
                                "score": round(best[0], 3),
                            }
                        )

                sale_match = None
                if pi["sniff"].get("sale_price") is not None and bom["sniff"].get("sale_price") is not None:
                    sale_match = abs(float(pi["sniff"]["sale_price"]) - float(bom["sniff"]["sale_price"])) < 0.051
                cost_match = None
                if pi["sniff"].get("real_cost") is not None and bom["sniff"].get("real_cost") is not None:
                    cost_match = abs(float(pi["sniff"]["real_cost"]) - float(bom["sniff"]["real_cost"])) < 0.051

                pairs.append(
                    {
                        "year": bucket["year"],
                        "order": order,
                        "pi_file": pi["name"],
                        "bom_file": bom["name"],
                        "pi_headers": pi["sniff"].get("headers_found") or [],
                        "bom_headers": bom["sniff"].get("headers_found") or [],
                        "name_overlaps": overlaps,
                        "overlap_count": len(overlaps),
                        "sale_match": sale_match,
                        "cost_match": cost_match,
                        "pi_sale": pi["sniff"].get("sale_price"),
                        "bom_sale": bom["sniff"].get("sale_price"),
                        "pi_real": pi["sniff"].get("real_cost"),
                        "bom_real": bom["sniff"].get("real_cost"),
                    }
                )

    pi_header_counter = Counter()
    bom_header_counter = Counter()
    for r in records:
        for h in r["sniff"].get("headers_found") or []:
            (pi_header_counter if r["kind"] == "PI" else bom_header_counter)[h] += 1

    overlap_name_counter = Counter()
    for p in pairs:
        for o in p["name_overlaps"]:
            overlap_name_counter[o["pi"][:40]] += 1

    summary = {
        "roots": [str(r) for r in ROOTS],
        "file_counts": {
            "PI": sum(1 for r in records if r["kind"] == "PI"),
            "BOM": sum(1 for r in records if r["kind"] == "BOM"),
        },
        "by_year": {},
        "orders_total": len(by_order),
        "orders_with_both": len(both),
        "orders_only_pi": len(only_pi),
        "orders_only_bom": len(only_bom),
        "both_orders": both,
        "only_pi_orders": only_pi,
        "only_bom_orders": only_bom,
        "pairs": pairs,
        "pi_headers": pi_header_counter.most_common(),
        "bom_headers": bom_header_counter.most_common(),
        "shared_header_concepts": sorted(set(pi_header_counter) & set(bom_header_counter)),
        "top_overlap_names": overlap_name_counter.most_common(30),
        "pairs_with_name_overlap": sum(1 for p in pairs if p["overlap_count"] > 0),
        "pairs_sale_match_true": sum(1 for p in pairs if p["sale_match"] is True),
        "pairs_sale_match_known": sum(1 for p in pairs if p["sale_match"] is not None),
        "pairs_cost_match_true": sum(1 for p in pairs if p["cost_match"] is True),
        "pairs_cost_match_known": sum(1 for p in pairs if p["cost_match"] is not None),
    }
    for y in ("2024", "2025", "2026"):
        summary["by_year"][y] = {
            "PI": sum(1 for r in records if r["year"] == y and r["kind"] == "PI"),
            "BOM": sum(1 for r in records if r["year"] == y and r["kind"] == "BOM"),
            "orders": len({r["order"] for r in records if r["year"] == y}),
            "both": sum(1 for o in both if by_order[o]["year"] == y),
        }

    OUT_JSON.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    write_html(summary)
    print("JSON", OUT_JSON, flush=True)
    print("HTML", OUT_HTML, flush=True)
    print(
        "PI",
        summary["file_counts"]["PI"],
        "BOM",
        summary["file_counts"]["BOM"],
        "both",
        summary["orders_with_both"],
        "pairs",
        len(pairs),
        flush=True,
    )


if __name__ == "__main__":
    main()
