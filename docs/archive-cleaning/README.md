# 历史订单自动清洗产物

**计划与执行留底：** [PLAN.md](PLAN.md)

统一脚本：`auto_clean_batches.py`（按文件名 + xlsx 内单号自动点选主报价；按文件夹名定类别；A/B/C/D 分册各一行）。

```text
python docs/archive-cleaning/auto_clean_batches.py batch1
python docs/archive-cleaning/auto_clean_batches.py batch2 batch3
python docs/archive-cleaning/auto_clean_batches.py batch4
```

| 批次 | 范围 | 总表 | 行数 |
|---|---|---|---:|
| Batch-1 | HELLOMISTERLEE 2025 | `batch1_hellomisterlee_2025.csv` | 251 |
| Batch-2 | HELLOMISTERLEE 2017–2024、2026 | `batch2_hellomisterlee_other_years.csv` | 857 |
| Batch-3 | SI LIGHTING 2017–2026 | `batch3_si_lighting.csv` | 207 |
| Batch-4 | CONNECTED / UNION / 004 / 005 / DDREAM / SSWEDO | `batch4_other_customers.csv` | 116 |
| **合计** | | | **1431** |

Batch-4 分客户：004=72，UNION=28，005=8，DDREAM=6，CONNECTED=2，SSWEDO=0。004 与 005 分列。

各批另有 `*_candidates.csv`。锁文件在 `E:\02 ORDER SHEET\_LOCK_FILES_QUARANTINE\`。

不含：008 OPTIC、999 BASKET。

## OSS 上传（官方 ossutil）

整理副本目录：`D:\clean data\orders\` → 桶 `rysenworks-erp-media` 前缀 `archive/`。

```text
# 需能读到 OSS_*（默认从仓库根 .env.production 加载；勿把密钥写入 git）
python docs/archive-cleaning/upload_archive_to_oss.py --dry-run --skip-hash
python docs/archive-cleaning/upload_archive_to_oss.py --limit 20 --skip-hash
python docs/archive-cleaning/upload_archive_to_oss.py --skip-hash --ignore-existing
python docs/archive-cleaning/upload_archive_to_oss.py --backfill-only
```

- 工具：`D:\clean data\tools\ossutil\...\ossutil.exe`（官方 2.4.1；原 E: 路径已迁到 D:）
- 映射表：`D:\clean data\index\oss_upload_manifest.csv`
- 日志：`D:\clean data\oss_upload_log.txt`
- **禁止**对 `archive/` 使用 ossutil `--delete`
- Batch CSV `oss_ready`：约 1429 行 `Y`；Batch-2 另有 2 行 `N`（空主报价、`no_suitable_quote_file`，仍保留总表行）

## PostgreSQL 索引入库（ERP archive 应用）

后端应用：`apps.archive`（`HistoricalOrder` / `ArchiveFile`）。页面入口：管理后台 `/console/archive`（仅管理员；非业务端导航，非 Admin Chatbot）。

```text
# 容器内迁移
docker compose exec backend python manage.py migrate archive

# 导入（需把 CSV 与 manifest 挂进/拷进容器，或在可访问 D:\clean data 的环境执行）
docker compose exec backend python manage.py import_archive_index \
  --csv-dir /import/docs/archive-cleaning \
  --orders-root "/import/clean-data/orders" \
  --manifest "/import/clean-data/index/oss_upload_manifest.csv"
```

元数据索引 + 签名预览已完成；Stage A2 已对 `primary_quote` `.xlsx` 做规则抽取（见下）。

### 入库结果留底（2026-11-02）

- `HistoricalOrder`：1429（CSV 1431 行；2 行因 `customer_folder+order_folder` 自然键合并）
- `ArchiveFile`：22950（全部 `upload_status=uploaded`）
- 已关联订单文件：22587；未关联：363
- `primary_quote`：1395；`cost`：1720
- 客户软匹配未命中样例：CONNECTED / DAONSYS / DAONSYS(중국 소주) / DDREAM / SI LIGHTING / UNION（`customer` 可空，不阻塞）

## Stage A2：主报价 xlsx 结构化抽取

**规则与方法论全文：** [quote-extract-methodology.md](quote-extract-methodology.md)（选表、表头映射、币种推断、零单价过滤、费用行、质量门、重抽验收）。

范围：仅 `ArchiveFile.role=primary_quote` 且扩展名 `.xlsx`；`openpyxl` 表头别名规则 `rules_v1`；写入待审核 `HistoricalQuote`。不含成本表、PDF、旧 `.xls`、LLM、正式生产订单。

### 多 sheet 选表（2026-11-05）

同一 xlsx 内常并存 **PI（Purchase Order）** 与 **PCB/BOM 零件表**。抽取不再只比「映射列数最多」，而是：

- **加分**：sheet 名含 Purchase Order / Proforma / PI / Quotation；单价列表头带 CNY/KRW；Description+Qty（及 Picture/币种表头）的 PI 布局
- **减分**：sheet 名含 PCB / BOM / Part List / 零件 / 物料；裸「单价」+ SPECIFICATION 类规格列（BOM 特征）

若全部候选业务分都很低，才回退为按列命中数选表（保证仅有 BOM 的文件仍可抽）。

**本地清洗建议**：`primary_quote` 尽量指向客户 PI 文件；BOM/零件成本表拆出主报价文件，或不要与 PI 同簿抢选。点选时优先 `(FINAL)` 等正式 PI，避免误把内嵌 PCB 页当成报价源。错抽后典型症状：审核台币种 `UNKNOWN`、品名为电阻电容等零件 → 质量门判噪声。

### 币种推断与零单价过滤（2026-11-05）

- **多单价列主列优先级**：**CNY > KRW > USD > 裸 Unit Price**（Real/SALE/Profit 永不入主列）。同表双列只入库一条主币种单价；次优列写入 `raw_payload.alt_price_header` / `alt_detected_currency` / `alt_unit_price` 备查，不拆两行、不进质量门。
- **显式表头**：`Unit price (CNY/KRW)` / 单元格含 `¥`/`₩` 等 → 直接入库对应币种。
- **裸 `Unit Price` / `单价` / `단가`**：无币种字样时，扫描信头区 + 文件名/`source_hint`；含东莞 / 瑞蕴 / Dongguan / RYSEN / `¥`/`CNY` → 默认 **CNY**；含 `₩`/`KRW` → **KRW**；否则仍 `UNKNOWN`。
- **零/负单价**：`unit_price is None` 或 `<= 0` 的数据行**不落库**（样品 0 价等本就不进召回，减少审核噪声）；单价 >0 的样品/模具费仍保留。
- **USD 已知边界**：可检出 `Unit price (USD)` 并写入 `raw_payload.detected_currency=USD`，但 `HistoricalQuote.currency` 暂无 USD 枚举，存储仍为 `UNKNOWN`，质量门判 junk。仅 USD、无 CNY/KRW 列时保持 junk；若需美元价召回，另立项加 `Currency.USD`。
- **不因 sheet 名含 `Total` 降权**：Misterlee 类文件常以 `Purchase Order(...)Total` 为唯一有效 PI sheet。

### PI / Quotation 抽取字段口径（2026-11-03 修正；2026-11-04 费用行+图片；订单品名+行类型）

- **入库**：`Description`/`品名` → 行 `product_name`（真实品名行）或费用原文（见下）；`Model`/`规格` → `spec_summary`；**`Remarks`/`비고` 优先写入 `spec_summary`**；`Q'ty` → `qty`；`Unit price (CNY/KRW)` / `price (CNY)` → `unit_price` + 币种；裸单价见上节信头推断。
- **排除**：`Item No.` 不再误当品名；`SALE` / `Real` / `Profit*` 不入库；`Real Price` 永不作为召回单价（仅有成本列无客户单价 → `QUOTE_COLUMNS_INCOMPLETE`）；单价 ≤0 行不入库。
- **订单级品名**：`HistoricalOrder.product_name` 由 `order_folder` 推导（去订单号与尾部 `MOLD`/`SAMPLE`/`ADD`/`비용` 等修饰）；空才自动填，不覆盖已有值。
- **行费用类型**：`HistoricalQuote.line_type` = `product|production|mold|sample|jig|rework|other_fee`；`fee_label` 保留格内费用/角色原文。分类优先级：**分区标题**（`금형비용`/`양산비용`/`샘플비용`）> 强关键词（`JIG`/修模）> Description 关键词 > qty≥100 启发式。
- **费用/角色行品名口径**：`금형`/`양산`/`JIG`/`금형비용` 等 → `product_name` = 订单目录品名，`fee_label` = 原文，`raw_payload.fee_line=true`。**不再**拼接 `夹名 / 费用词`。不因 Remarks 含费用词改写真实产品行；不做裸 `nRe` 子串匹配。
- **费用变体识别**：仍覆盖 `샘플비`/`샘플구매`/`N차 샘플 수정`/`금형비용 A`/`양산 금형비용`/`게토바시` 族（排除 `게토바시생산`）等；含 `합계`/`合计`/`total` 的合计行不补全。
- **存量回填（无需全量重抽）**：`python manage.py classify_historical_quotes`（先 `--dry-run`）批填订单品名并分类已有报价行。旧命令 `enrich_fee_historical_quotes` 仍可用，但语义已切到新口径。
- **嵌入图**：第二遍非 read_only 扫描目标 sheet；仅 png/jpeg；锚点行 0-based+1 对齐数据行；同行多图优先 Picture 列；&lt;2KB 或 &gt;5MB 跳过；上传 OSS 写 `HistoricalQuote.image_oss_key`，审核列表返回签名 `image_url`。emf/wdp/PDF/xls 不抽图；无图不导致文件 FAILED。
- **重抽**：抽取规则大变更时可用 `--replace-all`；本轮订单品名/行类型优先走 `classify_historical_quotes` 库内回填。

```text
# 试点（Batch-1 + confidence=high，limit 50）
docker compose run --rm --no-deps \
  -v "D:/clean data/orders:/import/orders:ro" \
  -e ARCHIVE_ORDERS_ROOT=/import/orders \
  --entrypoint python backend manage.py extract_archive_quotes \
  --batch batch1 --confidence high --role primary_quote --ext xlsx --limit 50 --sync

# 全量 primary_quote xlsx
docker compose run --rm --no-deps \
  -v "D:/clean data/orders:/import/orders:ro" \
  -e ARCHIVE_ORDERS_ROOT=/import/orders \
  --entrypoint python backend manage.py extract_archive_quotes \
  --role primary_quote --ext xlsx --sync
```

管理端：`/console/archive` 可查看抽取行、编辑纠正、通过/驳回、单文件重跑；批量试点按钮入队 RQ `archive` 队列。

### Batch-1 试点报告（2026-11-02）

- 筛选：`batch1` + `confidence=high` + `primary_quote` + `.xlsx`，`--limit 50`，`--sync`（非 dry-run）
- 尝试 50；成功 39；失败 11
- 置信度行数：high=0，medium=5，low=116（成功文件共落库 121 行草稿）
- 失败原因 Top：`QUOTE_COLUMNS_INCOMPLETE:11`（多为 Order Sheet 布局，缺单价列；状态可查，非静默成功）
- 未写正式生产订单；未抽 cost/PDF；未接 LLM

### 全量 primary_quote xlsx 报告（2026-11-02）

- 候选：`primary_quote` + `.xlsx` 共 **1365**；跑完后 `extracted=731` / `failed=634` / 未处理=0
- `HistoricalQuote`：**2236** 行（全部 `review_status=pending`）
- 置信度：high=0，medium=52，low=2184
- 续跑命令摘要（`--skip-done`）：attempted=1106 ok=662 failed=444；`error_top=QUOTE_COLUMNS_INCOMPLETE:441, QUOTE_ROWS_EMPTY:2, XLSX_TOO_LARGE:1`
- 说明：大量 primary 实际为 Order Sheet（无单价列）→ 明确失败而非静默成功；大表已改为 `read_only`+`iter_rows`，避免卡死
- 日志：`docs/archive-cleaning/a2_full_extract_log.txt`
- 审核入口：`/console/archive`（仅管理员）

## Stage C：Admin Chatbot 加成 / 汇率 / 公式草稿（2026-11-03）

- 入口：管理后台内切换进入「智能报价台 / 스마트 견적대」（路由 `/admin-chatbot`，仅管理员）
- 后端：`apps.pricing`（`PricingRule` 版本发布、`ExchangeRateSnapshot` 手填、`QuoteDraft` 公式校验与审批）
- 公式：`formula_krw = cost_cny × (1 + markup_rate) × fx_rate_cny_krw`
- 种子：`python manage.py seed_pricing_rules --publish`（BOM 38% / PVC 35% / PCB 50%）
- 不含：Kakao、汇率 API、运费税模具包装、正式生产订单

## Stage D：AI 综合历史 KRW 建议（2026-11-03）

- 召回：关键词匹配 `HistoricalQuote`（A+B 后叠加 medium/high + 质量门）；跨客户脱敏
- API：`POST /api/pricing/quote-drafts/suggest/`；创建/更新草稿可选 `with_ai=true`
- UI：智能报价台草稿页公式价 + AI 建议价 / 风险 / 脱敏候选
- Gemini 不可用 → `ai_status=unavailable` 降级（中位 KRW / 公式参考）；无候选 → `blocked`
- 不含：报价向量库、Kakao、自动正式订单

## 审核 + 召回增强 A+B（2026-11-03）

- **单据语义**：Proforma Invoice = 有价报价源；Order Sheet = 内部无价看单，不当报价检索。
- **召回准入**：`approved|pending` + `medium|high` + 质量门（单价>0、CNY|KRW、品名有效）。`approved+low` 不进。无命中时 `ai_payload.diagnostics` 含原因。
- **审核入口**：Console「报价审核」`/console/archive-quotes`（筛选 / 批量通过驳回≤200 / 编辑置信度）
- **噪声清理**：`python manage.py reject_junk_historical_quotes --dry-run`（正式执行去掉 `--dry-run`）
- **不做**：向量库、Kakao、重跑主报价点选 / 全量重抽
