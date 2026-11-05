# 历史报价 xlsx 抽取规则与方法论

> 版本口径：`rules_v1`（实现：`backend/apps/archive/extractors/quote_xlsx.py`）  
> 文档日期：2026-11-05  
> 相关运维与批次说明见 [README.md](README.md)

本文描述 **Stage A2：主报价结构化抽取** 的完整规则、决策顺序与质量边界，供审核、重抽与后续规则迭代对照。不替代代码；规则变更后应同步更新本文与单测。

---

## 1. 目标与边界

### 1.1 要解决什么

从本地清洗 / OSS 归档的客户 **PI / Quotation / Purchase Order** 类 `.xlsx` 中，抽出可审核、可召回的历史单价行，写入 `HistoricalQuote`（默认 `review_status=pending`），供：

- 管理端报价审核（`/console/archive-quotes`）
- AI / 公式报价召回（`apps.pricing.recall`）

### 1.2 明确不做

| 不做 | 说明 |
|------|------|
| 成本表 / PCB BOM 当主报价 | 选表会降权；本地清洗应把 `primary_quote` 指到客户 PI |
| PDF / 旧 `.xls` / 扫描件 OCR | 本阶段仅 `.xlsx` + `openpyxl` |
| LLM 理解表格 | 纯表头别名 + 启发式规则 |
| 写入正式生产订单 | 只落 `HistoricalQuote` / 订单目录品名等归档字段 |
| 本阶段入库可召回 USD | 可检出 `USD`，存储仍 `UNKNOWN`（已知边界） |

### 1.3 输入前提

- `ArchiveFile.role = primary_quote`
- 扩展名 `.xlsx`
- 文件大小 ≤ 25MB
- 本地或挂载路径可通过 `ARCHIVE_ORDERS_ROOT` / OSS 物化

---

## 2. 端到端流水线

```text
primary_quote.xlsx
        │
        ▼
 ┌──────────────┐
 │ 多 sheet 选表 │  业务加权分 → 回退列命中数
 └──────┬───────┘
        ▼
 ┌──────────────┐
 │ 表头映射      │  别名 + 单价列/品名列排序；拒绝 Item No./Real/Profit
 └──────┬───────┘
        ▼
 ┌──────────────┐
 │ 行抽取        │  字段填充 → 币种推断 → 跳过无效/零价行
 └──────┬───────┘
        ▼
 ┌──────────────┐
 │ 语义补全      │  订单品名、费用行、line_type、分区标题
 └──────┬───────┘
        ▼
 ┌──────────────┐
 │ 嵌入图（可选）│  png/jpeg → OSS → image_oss_key
 └──────┬───────┘
        ▼
 ┌──────────────┐
 │ 落库          │  HistoricalQuote；--replace-all 可清旧行
 └──────────────┘
```

命令入口：

```text
python manage.py extract_archive_quotes \
  --role primary_quote --ext xlsx --sync [--file-id N] [--replace-all]
```

`--replace-all`：删除该文件下全部旧报价行再插入。若新规则导致 **整表无有效行**（如全部单价 ≤0）抛出 `QUOTE_ROWS_EMPTY`，仍会清空旧 junk，并将文件标为 `FAILED`。

---

## 3. 多 Sheet 选表方法论

同一簿常并存 **客户 PI** 与 **PCB/BOM 零件表**。不能只比「映射到的列数最多」，否则 BOM 的 `DESCRIPTION/QTY/单价` 会抢走 PI。

### 3.1 扫描

- 每个 sheet 只读前 `HEADER_SCAN_ROWS`（25）行、`MAX_SCAN_COLS`（40）列
- 识别候选表头行（至少映射到 2 个业务字段）
- 给每个候选算 **业务分**

### 3.2 业务加分 / 减分

| 信号 | 分值倾向 | 含义 |
|------|----------|------|
| sheet 名含 Purchase Order / Proforma / Quotation / `\bPI\b` | **+30** | 客户报价页 |
| 单价列表头含 CNY/KRW | **+40** | 可召回币种 |
| Description + Qty +（Picture 或币种单价） | **+10** | PI 布局 |
| sheet 名含 PCB / BOM / Part List / 零件 / 物料 | **-50** | 零件表 |
| 裸「单价/단가/price」+ SPECIFICATION 类规格列 | **-25** | BOM 特征 |

> **不因** sheet 名含 `Total` 减分。Misterlee 等模板常以 `Purchase Order(...)Total` 为 **唯一** 有效 PI sheet。

### 3.3 回退

若全部候选业务分都很低，回退为按 **列命中数** 选表，保证「只有 BOM 的文件」仍能抽出（后续由质量门 / 审核消化）。

### 3.4 本地清洗建议

- `primary_quote` 尽量指向客户正式 PI（如带 `(FINAL)`）
- BOM / 成本表不要与 PI 同文件抢选，或拆出独立文件标 `cost`
- 错抽典型症状：币种 `UNKNOWN`、品名为电阻电容 → 召回质量门 junk

---

## 4. 表头映射规则

### 4.1 别名 → 字段

方法：`normalizeHeader` 后精确/前缀匹配 `HEADER_ALIASES`。核心字段：

| 逻辑字段 | 常见表头（节选） |
|----------|------------------|
| `product_name` | Description / 品名 / 품명 / product name |
| `spec_summary` | Model / 规格 / specification（中间列） |
| `qty` | Q'ty / 数量 / 수량 |
| `unit_price` | Unit price (CNY/KRW) / 单价 / 단가 / price (CNY) |
| `currency` | 币种 / currency |
| `quote_date` | 报价日期 / date |
| `remarks` | Remarks / 비고 / 备注 → **优先写入** `spec_summary` |

### 4.2 显式拒绝（永不映射业务单价/品名）

- `Item No.` / 序号类：禁止当品名
- `SALE` / `Real` / `Real Price` / `Profit*`：内部成本或毛利，**永不作为召回单价**
- 仅有 Real Price、无客户单价列 → `QUOTE_COLUMNS_INCOMPLETE`

### 4.3 多候选列择优

- **单价列硬优先级**：**CNY > KRW > USD > 裸 Unit Price**（`_rankUnitPriceHeader`：CNY+30 / KRW+20 / USD+8）；含 `total`/`amount` 的合计列降权；Real/SALE/Profit 永不入选
- **双列只入主列**：次优单价列写入 `raw_payload.alt_price_header`、`alt_detected_currency`、能解析时再写 `alt_unit_price`；不拆成两行 HistoricalQuote
- **品名列**：Description / 品名 优先于笼统 `product`

### 4.4 必填列

抽取前必须能映射到：品名（或规格可回填品名）、数量、单价。否则 `QUOTE_COLUMNS_INCOMPLETE`。

---

## 5. 数据行抽取规则

对选中 sheet，自表头下一行起最多扫 `MAX_DATA_ROWS`（500）行。

### 5.1 字段填充顺序（单行）

1. 读映射列：品名、规格、数量、单价、日期、币种列、Remarks  
2. **Remarks 优先** 作为存库 `spec_summary`；否则用 Model/规格  
3. 若品名无效（空、纯数字、合计行）但 Model 有效 → 用品名回退为 Model  
4. 解析数量/单价为 `Decimal`；识别分区标题行（模具/量产/样品费用区）  
5. 推断币种 → 规范化入库币种  
6. 置信度打分  
7. **落库过滤**（见 5.3）

### 5.2 有效品名

`isValidExtractedProductName`：

- 非空
- 非纯数字序号
- 非 `Total` / `合计` / `합계` 等合计行标签

### 5.3 落库过滤（硬规则）

必须同时满足才写入草稿：

| 条件 | 说明 |
|------|------|
| 有有效品名 | 见上 |
| `qty` 非空 | |
| `unit_price` 非空 **且 > 0** | `None` / `≤0` **不落库**（样品 0 价等减噪） |
| 非纯数字/合计假品名 | 再次校验 |

> 单价 >0 的样品费、模具费行仍保留，靠 `line_type` / `fee_label` 区分。

### 5.4 置信度 `extract_confidence`

| 等级 | 条件 |
|------|------|
| `high` | 品名 + 数量 + 单价 + CNY/KRW + 报价日期 |
| `medium` | 品名 + 数量 + 单价 + CNY/KRW（无日期） |
| `low` | 有品名+数量+单价，但币种非 CNY/KRW（如仍 UNKNOWN） |

---

## 6. 币种推断方法论

存储枚举当前仅：`CNY` | `KRW` | `UNKNOWN`。

### 6.1 决策流

```text
单价列表头 / 表头区
        │
        ├─ 含 CNY/KRW 字样或 ¥/₩/元/원 … → 该币种
        ├─ 含 USD … → detected=USD，入库仍 UNKNOWN
        └─ 裸 Unit Price / 单价 / 단가
                │
                ├─ 文件名 / source_hint 含币种提示 → 用之
                └─ 扫描信头区（表头行附近单元格）
                        ├─ 东莞 / 瑞蕴 / Dongguan / RYSEN / hellomisterlee.com / ¥ / CNY → CNY
                        ├─ ₩ / KRW → KRW
                        └─ 否则 UNKNOWN
```

行级仍可用单元格内符号覆盖 sheet 默认值。`raw_payload` 保留：

- `detected_currency`：规则检出值（可含 USD）
- `sheet_currency_default`：sheet 默认推断
- `price_header`：实际选用的单价列表头原文

### 6.2 已知边界：USD

- 可识别 `Unit price (USD)` 等；与 CNY 同表时主列取 CNY，USD 进 `alt_*`
- **仅 USD 列**：**不**扩 `HistoricalQuote.Currency.USD` 前，存储为 `UNKNOWN` → 质量门 junk
- 排查看 `raw_payload.detected_currency=USD`；若需美元召回另立项

### 6.3 设计原则

- **显式表头优先于信头猜测**
- **多列时主路径固定 CNY > KRW**（工厂出厂价召回）；不按客户切换主币种
- 单元格多提示并存时 `detectCurrency` 扫描顺序仍为 CNY → KRW → USD
- 仅对裸单价表头启用东莞信头默认，降低误杀纯韩系 PI 的风险

---

## 7. 订单品名与费用行语义

落库前 `applyQuoteSemantics`（可另用 `classify_historical_quotes` 对存量回填，无需全量重抽）。

### 7.1 订单级品名

`HistoricalOrder.product_name` 由 `order_folder` 推导：去掉订单号前缀与尾部 `MOLD` / `SAMPLE` / `ADD` / `비용` 等修饰；**仅空值时自动填**，不覆盖人工值。

### 7.2 行类型 `line_type`

取值：`product | production | mold | sample | jig | rework | other_fee`

分类优先级：

1. 分区标题（如 `금형비용` / `양산비용` / `샘플비용`）
2. 强关键词（JIG / 修模等）
3. Description 费用短语
4. `qty ≥ 100` 等启发式（偏产品行）

### 7.3 费用 / 角色行品名口径

识别为费用或角色行（模具、量产、JIG、样品费等）时：

- `product_name` ← **订单目录品名**（便于按产品召回）
- `fee_label` ← 格内原文
- `raw_payload.fee_line = true`

**不再**拼接 `夹名 / 费用词`。不因 Remarks 含费用词改写真实产品行；不做裸 `nRe` 子串匹配。含 `합계`/`合计`/`total` 的合计行不补全。

---

## 8. 嵌入图规则（辅）

- 第二遍非 `read_only` 打开目标 sheet
- 仅 **png / jpeg**；emf、wdp、PDF、xls 不抽图
- 锚点行与数据行对齐；同行多图优先 Picture 列
- 体积：`< 2KB` 或 `> 5MB` 跳过
- 上传 OSS → `HistoricalQuote.image_oss_key`；审核列表签名 `image_url`
- **无图不导致文件 FAILED**

---

## 9. 质量门与召回准入（下游）

抽取落库 ≠ 可召回。`apps.pricing.recall.qualityFilterQ` 口径：

| 条件 | 要求 |
|------|------|
| 审核状态 | `approved` 或 `pending` |
| 置信度 | `medium` 或 `high`（`approved+low` 不进） |
| 单价 | `> 0` |
| 币种 | `CNY` 或 `KRW` |
| 品名 | 有效（非序号/合计） |

批量清理噪声：

```text
python manage.py reject_junk_historical_quotes --dry-run
```

单据语义：**Proforma / 有价 PI** = 报价源；**Order Sheet**（无单价）= 内部看单，抽取应失败为 `QUOTE_COLUMNS_INCOMPLETE`，不当检索源。

---

## 10. 错误码（抽取层）

| code | 含义 |
|------|------|
| `UNSUPPORTED_FORMAT` | 非 `.xlsx` |
| `XLSX_TOO_LARGE` | 超过大小上限 |
| `XLSX_OPEN_FAILED` / `INVALID_XLSX` | 打不开或损坏 |
| `QUOTE_HEADER_NOT_FOUND` | 无可用表头 |
| `QUOTE_COLUMNS_INCOMPLETE` | 缺品名/数量/客户单价列 |
| `QUOTE_ROWS_EMPTY` | 有表头但过滤后无有效行（含全零单价） |
| `ARCHIVE_ROLE_INVALID` | 非 `primary_quote` |

---

## 11. 重抽与验收方法论

### 11.1 何时重抽

| 变更类型 | 建议 |
|----------|------|
| 选表 / 币种 / 零价过滤 / 表头映射 | `--replace-all` 针对受影响 `source_file_id` |
| 仅订单品名 / `line_type` | 优先 `classify_historical_quotes`，避免全库 wipe |
| 规则未变、单文件修坏 | `--file-id` + `--replace-all --sync` |

### 11.2 验收清单（模板）

1. 单测：`QuoteXlsxExtractorTests`（含 PI vs BOM、裸单价信头 CNY、USD→UNKNOWN、零价跳过）  
2. 样本单：如 `RY-DL-HM-26-197` → 币种 CNY、置信度 medium+、质量门 ok  
3. 全库 junk 结构：`currency_UNKNOWN` 中「Total + 裸 Unit Price」应接近 0；`price_le_0` 接近 0  
4. USD 样本：`detected_currency=USD` 仍可见，存储 UNKNOWN  
5. 显式 `Unit price (CNY/KRW)` 回归不回归

### 11.3 2026-11-05 币种续修后留底（参考）

| 指标 | 约数 |
|------|------|
| 合格 / junk | ~1212 / 9 |
| Total + 裸 Unit Price 仍 UNKNOWN | 0 |
| `price_le_0` | 0 |
| 剩余 junk | 主要为 USD 边界（约 9 条） |

---

## 12. 设计原则（方法论摘要）

1. **客户卖价优先**：Unit price (CNY/KRW) 进召回；Real/SALE/Profit 永不进。多列时 **CNY > KRW >（不召回）USD**。  
2. **结构先于内容**：先选对 PI sheet，再谈行解析；BOM 用名称与布局降权。  
3. **显式优于猜测**：表头带币种 > 信头推断 > UNKNOWN；猜测仅限裸单价场景。  
4. **噪声不入库**：零/负单价、序号品名、合计行在抽取层直接丢掉，减少审核与召回污染。  
5. **可追溯**：`raw_payload` 保留 sheet、表头、行号、mapping、`detected_currency`、method=`rules_v1`。  
6. **小步重抽**：规则变更按受影响文件 `--replace-all`，避免无差别全库 wipe。  
7. **文档与单测同级**：口径变更必须改测试与本文，禁止「只改代码口头约定」。

---

## 13. 代码与命令索引

| 用途 | 位置 |
|------|------|
| 抽取核心 | `backend/apps/archive/extractors/quote_xlsx.py` |
| 落库 / replace-all | `backend/apps/archive/services.py` → `extractPrimaryQuoteFile` / `persistQuoteDrafts` |
| 管理命令 | `extract_archive_quotes`、`classify_historical_quotes`、`reject_junk_historical_quotes` |
| 召回质量门 | `backend/apps/pricing/recall.py` |
| 单测 | `backend/apps/archive/tests_extract.py` |
| 运维批次 README | [README.md](README.md) |

```text
# 单文件重抽示例（需挂载订单根）
docker compose run --rm --no-deps \
  -v "D:/clean data/orders:/import/orders:ro" \
  -e ARCHIVE_ORDERS_ROOT=/import/orders \
  --entrypoint python backend manage.py extract_archive_quotes \
  --file-id <ID> --replace-all --sync
```
