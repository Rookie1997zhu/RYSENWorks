---
name: 双币种主列优先级
overview: 固化主单价列优先级 CNY > KRW > USD（USD 仍不召回）；双列时只入库主列，副币种写入 raw_payload 备查；补单测与文档，按需重抽误选韩元主列的文件。
todos:
  - id: rank-cny-first
    content: quote_xlsx：单价列排序 CNY>KRW>USD，并记录 alt_*
    status: completed
  - id: dual-currency-tests
    content: 单测双列 CNY+KRW / CNY+USD 与仅 USD/KRW 回归
    status: completed
  - id: dual-currency-docs
    content: 方法论与 README 补主列优先级与副币种 payload
    status: completed
  - id: dual-currency-reextract
    content: 定向重抽误选 KRW 主列的双列文件并验收
    status: completed
isProject: false
---

# 双币种主列优先级（CNY > KRW > USD）

## 目标与范围

**做**
- 多单价列并存时，主列硬优先级：**CNY > KRW > USD > 裸 Unit Price**（Real/SALE/Profit 仍排除）。
- 只入库一条主币种单价；若存在次优单价列，写入 `raw_payload` 备查（不拆成两行、不进质量门）。
- 仅 USD 列：保持现状（`detected_currency=USD` → 存储 `UNKNOWN` → junk），本轮不加 `Currency.USD`。
- 单测 + 方法论/README 口径同步。

**不做**
- 不按客户/信头切换主币种（方案 2）。
- 不加 USD 召回、不改质量门公式、不做汇率折算。
- 不做全库 wipe；仅对「本应选 CNY 却落成 KRW/USD」的受影响文件 `--replace-all`。

## 现状缺口

[`_rankUnitPriceHeader`](backend/apps/archive/extractors/quote_xlsx.py) 里 CNY 与 KRW 同为 `+20`，USD 为 `+8`。因此 **CNY+USD 已偏向 CNY**，但 **CNY+KRW 同分**，稳定排序下可能误选先出现的韩元列。

```mermaid
flowchart TD
  cols[单价列候选] --> rank[按币种加权排序]
  rank --> primary[主列入库 currency]
  rank --> alt[次优列写入 raw_payload]
  primary --> cny{主列币种}
  cny -->|CNY或KRW| store[存储并可达质量门]
  cny -->|USD| unk[存储 UNKNOWN junk]
```

## 实现步骤

1. **改单价列排序**（[`quote_xlsx.py`](backend/apps/archive/extractors/quote_xlsx.py)）
   - `_rankUnitPriceHeader`：CNY `+30`，KRW `+20`，USD `+8`，其余「unit price/单价」保持基础分；Real/Profit 仍 `-100`。
   - `_headerMapsFromRows` 选定主列后，若候选 ≥2，把次优写入后续抽取用的 labels 旁路信息（见下步），避免只丢弃。

2. **副币种备查**（同文件 `_extractRowsFromSheet`）
   - 选中主 `unit_price` 列后，记录次优列：`raw_payload.alt_price_header`、`alt_detected_currency`；同行可读则再写 `alt_unit_price`（字符串/数值即可）。
   - 不新增模型字段、不改 API 契约；审核台暂不强制展示。

3. **单测**（[`tests_extract.py`](backend/apps/archive/tests_extract.py)）
   - 同表 `Unit price (CNY)` + `Unit price (KRW)` → 入库 CNY，主价取人民币列，`alt_*` 指向 KRW。
   - 同表 `Unit price (CNY)` + `Unit price (USD)` → 入库 CNY，`alt` 为 USD。
   - 仅 `Unit price (USD)` → 存储 UNKNOWN、`detected_currency=USD`（回归）。
   - 仅 KRW → 仍 KRW（回归）。

4. **文档**
   - 更新 [`docs/archive-cleaning/quote-extract-methodology.md`](docs/archive-cleaning/quote-extract-methodology.md) 与 [`README.md`](docs/archive-cleaning/README.md) 币种节：主列优先级与副币种 payload 约定；明确仅 USD 仍 junk。

5. **定向重抽**
   - 列出 `price_header` 含 KRW、且同文件表头还存在 CNY 单价列的 `source_file_id`（抽取 dry-run 或打开 xlsx 扫表头）；对这些文件 `--replace-all --sync`。
   - 纯 USD 的 9 条（如 `RY-DL-HM-26-016` / file `12827`）**不重抽期望变合格**；验收时仍 junk。

## 风险与缓解

命中面：无列表 API / 无 OSS 契约变更；属抽取规则与少量重抽。

| 风险 | 缓解 |
|------|------|
| 韩系双列单被强制 CNY，业务想用韩元价 | 本轮已拍板工厂召回主路径为 CNY；副列留在 `alt_*` 可人工核对 |
| 同分逻辑改动影响已正确样本 | 单测锁 CNY/KRW/USD 四类；重抽范围仅「KRW 主列但存在 CNY 列」 |
| `alt_unit_price` 解析失败 | 允许仅写 header/currency，不阻塞主列落库 |

## 验收标准

1. 单测：CNY+KRW → 主 CNY；CNY+USD → 主 CNY；仅 USD → UNKNOWN；仅 KRW → KRW。
2. 双列样本 `raw_payload` 含 `alt_price_header`（及能解析时的 `alt_unit_price`）。
3. 受影响双列文件重抽后主币种为 CNY，质量门 ok（单价>0 前提下）。
4. `RY-DL-HM-26-016` 类仅 USD 行仍 junk；全库不因本轮引入 USD 可召回。
5. 方法论文档写明优先级：**CNY > KRW >（不召回）USD**。

## 建议的下一步

确认本方案后进入 `feature-implementation`，严格按上述步骤改抽取与文档，再定向重抽。