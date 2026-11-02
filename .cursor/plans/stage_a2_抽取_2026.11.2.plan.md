---
name: Stage A2 抽取
overview: Stage A2（1A+2A）：仅对 ArchiveFile.role=primary_quote 的 .xlsx 做 openpyxl 规则抽取，写入待审核 HistoricalQuote；RQ 异步解析 + Console 审核/重跑；不含成本表、PDF/xls 与 LLM。
todos:
  - id: a2-models
    content: 新增 HistoricalQuote 模型与 parse_status 扩展迁移
    status: completed
  - id: a2-extractor
    content: 实现 quote_xlsx rules_v1 抽取器 + 基础测试
    status: completed
  - id: a2-rq-api
    content: archive RQ 队列、extract job、管理命令与管理端 API
    status: completed
  - id: a2-console
    content: Console 抽取结果展示/编辑/审核/重跑 + i18n
    status: completed
  - id: a2-pilot
    content: Batch-1 试点统计后全量 primary_quote xlsx，并更新文档勾选
    status: completed
isProject: false
---

# Stage A2：历史主报价 xlsx 结构化抽取

## 拍板口径（已确认）

- **范围 1A**：只抽 `ArchiveFile.role=primary_quote` 且扩展名为 `.xlsx` 的文件。
- **方式 2A**：`openpyxl` 表头别名 / 启发式规则 + 字段级置信度；低置信进人工审核。
- **不做**：`cost` 成本表、PDF、旧 `.xls`、LLM 补全、写入正式生产 `orders`、Stage C 加成/汇率。

## 目标与范围

**做**

- 新增 `HistoricalQuote`（对齐 V6.4 `historical_quotes` 最小集），关联 `HistoricalOrder` + 源 `ArchiveFile`。
- 规则抽取器：从 OSS 拉取 xlsx → 识别工作表/表头 → 抽出品名规格、数量、币种、单价、报价日期（尽量）→ 写草稿行。
- RQ 队列 `archive`：批量/单文件入队解析；更新 `ArchiveFile.parse_status` 与 `HistoricalOrder.parse_status`。
- Console（[`ConsoleArchiveView.vue`](frontend/src/views/console/ConsoleArchiveView.vue)）扩展：查看抽取结果、编辑纠正、通过/驳回、触发重解析；仅管理员。
- 先跑 **Batch-1 + `confidence=high` + 有 primary_quote** 试点，再全量 primary_quote xlsx。

**不做**

- `bom_items` / `supplier_costs`（留给成本表轮次）。
- 自动「最新有效报价」业务裁决上线（本轮只落库 + 审核状态，比较逻辑可后续）。
- Admin Chatbot / Kakao / AI 建议价。

## 数据流

```mermaid
flowchart LR
  af[ArchiveFile_primary_quote_xlsx]
  q[RQ_archive_queue]
  ex[QuoteExtractService]
  hq[HistoricalQuote_pending]
  ui[Console_review]
  af --> q --> ex --> hq --> ui
  ui -->|approve_reject_reparse| hq
  ui -->|reparse| q
```

## 数据模型（扩 [`backend/apps/archive/models.py`](backend/apps/archive/models.py)）

**HistoricalQuote**

- FK：`historical_order`、`source_file`（ArchiveFile）
- 业务字段：`product_name`、`spec_summary`、`qty`、`currency`（CNY/KRW/UNKNOWN）、`unit_price`、`quote_date`（可空）
- 元数据：`extract_confidence`（high/medium/low）、`extract_method`（固定 `rules_v1`）、`raw_payload`（JSON：命中 sheet、表头映射、原始单元格摘录）
- 审核：`review_status`（pending/approved/rejected）、`reviewed_by`、`reviewed_at`、`review_notes`
- 约束：同一 `source_file` 可多行（一表多产品行）；重跑前软替换同 `source_file` 且 `review_status=pending` 的旧草稿，**已 approved 不自动覆盖**

扩展状态：

- `HistoricalOrder.parse_status` 增加 `extracted` / `extract_failed` / `extract_partial`
- 解析成功后 `ArchiveFile.parse_status=extracted`；失败 `failed` 并写 `notes`/日志

## 抽取规则（`rules_v1`）

落在新模块如 [`backend/apps/archive/extractors/quote_xlsx.py`](backend/apps/archive/extractors/quote_xlsx.py)，风格参考 [`material_arrivals/parser.py`](backend/apps/material_arrivals/parser.py)：

1. 仅处理 `.xlsx`；其它 primary_quote 标 skip/failed（明确原因 `UNSUPPORTED_FORMAT`）。
2. 用现有 OSS storage 读对象到临时文件（复用 [`oss_storage.materializeStorageFile`](backend/apps/common/oss_storage.py) 同类能力或按 `oss_key` 直接 get）。
3. 扫描前 N 行找表头别名（中英韩常见列：品名/规格/数量/单价/币种/日期等）；多 sheet 取「命中列最多」的一张。
4. 必填齐（品名或规格、数量、币种、单价）→ 至少 `medium`；再含可解析报价日 → 可升 `high`；缺关键字段 → `low` 仍落库待审或整文件 `failed`（缺到无法成行时 failed）。
5. 金额/数量解析容错（千分位、货币符号）；币种从列值或表头/文件名启发式推断，推断失败标 `UNKNOWN` + 降置信。

试点命令：`manage.py extract_archive_quotes --batch batch1 --role primary_quote --ext xlsx --limit 50 --dry-run` / 正式入队。

## 异步任务与 API

- [`settings.RQ_QUEUES`](backend/config/settings.py) 新增 `archive`（timeout 建议 600s）；[`docker-compose.yml`](docker-compose.yml) worker：`rqworker pdf notify hs archive`。
- `apps.archive.tasks.extractPrimaryQuoteJob(file_id)`：幂等、显式异常日志、失败更新状态。
- API（管理员 `IsAdminRole`，挂在现有 archive 路由下）：
  - `POST /api/archive/files/{id}/extract/` 入队单文件
  - `POST /api/archive/historical-orders/extract/` 按筛选批量入队（batch/confidence/limit）
  - `GET /api/archive/historical-quotes/` 列表筛选（order、review_status、confidence）
  - `GET/PATCH /api/archive/historical-quotes/{id}/` 查看与人工改字段
  - `POST /api/archive/historical-quotes/{id}/approve|reject/`
- 列表 Brief 不含 `raw_payload`；详情才返回。

## 前端（Console）

在 [`ConsoleArchiveView.vue`](frontend/src/views/console/ConsoleArchiveView.vue) 或同级抽屉/子页：

- 订单详情中展示该单 `HistoricalQuote` 列表（置信度、审核状态、关键字段）。
- 操作：触发抽取、编辑保存、通过、驳回、对源文件重跑。
- i18n：`console.archive.*` 增补；请求走 [`frontend/src/api/index.js`](frontend/src/api/index.js)。

## 实现步骤

1. 模型 + 迁移；扩展 `parse_status` 枚举。
2. 实现 `quote_xlsx` 抽取器 + 单元测试（用 2～3 个脱敏/样例 fixture 或合成表头用例）。
3. RQ `archive` 队列、task、management command（dry-run/limit/batch）。
4. 管理端 API + 权限。
5. Console UI + i18n。
6. 开发环境：migrate → 试点 Batch-1 50 单 → 看 high/medium/low 分布 → 再全量 primary_quote xlsx；更新 V6.4 §16.4 与 archive-cleaning README 勾选说明。

## 风险与缓解

| 命中面 | 风险 | 缓解 |
|---|---|---|
| B 外部/文件 | 大 xlsx / OSS 拉取拖垮 worker | 单文件超时；临时文件必删；先 limit 试点 |
| A 列表 | raw_payload 膨胀 | 列表不含 raw；分页 |
| D 权限 | 非管理员触达抽取结果 | `IsAdminRole` + 仅 Console |
| 数据 | 表头异构导致召回低 | 置信度分级 + 人工审核；表头别名表可迭代，不引入 LLM |
| 数据 | 重跑覆盖已审数据 | approved 保留；仅替换 pending |

判定：primary_quote 量级约千级文件，需队列与分页；本轮无需搜索引擎。

## 验收标准

1. 对样例 primary_quote `.xlsx`，dry-run/正式可产出含必填字段的 `HistoricalQuote`，并带 `raw_payload` 与置信度。
2. 非 `.xlsx` primary_quote 不静默成功，状态/原因可查。
3. 管理员可入队、列表、改字段、approve/reject；采购/客户角色 403。
4. 重跑不覆盖已 `approved` 行；pending 可被新草稿替换。
5. Batch-1 试点报告输出：尝试数、成功数、high/medium/low、失败原因 Top。
6. 未写入正式生产订单表；未抽 cost/PDF；未接 LLM。

## 建议的下一步

确认本方案后进入 `feature-implementation`。成本表抽取与 LLM 补难例单独立项，不并入本轮。
