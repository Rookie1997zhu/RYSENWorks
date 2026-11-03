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

范围：仅 `ArchiveFile.role=primary_quote` 且扩展名 `.xlsx`；`openpyxl` 表头别名规则 `rules_v1`；写入待审核 `HistoricalQuote`。不含成本表、PDF、旧 `.xls`、LLM、正式生产订单。

### PI / Quotation 抽取字段口径（2026-11-03 修正）

- **入库**：`Description`/`品名` → `product_name`；`Model`/`规格` → `spec_summary`（品名为空或纯数字时用规格回填品名）；`Q'ty` → `qty`；`Unit price (CNY/KRW)` / `price (CNY)` → `unit_price` + 币种。
- **排除**：`Item No.` 不再误当品名；`Remarks` / `Note` / `SALE` / `Real` / `Profit*` 不入库；`Real Price` 永不作为召回单价（仅有成本列无客户单价 → `QUOTE_COLUMNS_INCOMPLETE`）。
- **重抽**：修表头映射后需 `--replace-all` 覆盖旧行（旧数据大量数字品名），再 `reject_junk_historical_quotes` 清噪声。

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
