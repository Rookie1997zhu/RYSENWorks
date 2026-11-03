---
name: Stage D AI报价
overview: Stage D（已拍板 1A+2B）：在智能报价台基于关键词召回历史报价候选，经 Gemini 挑选并生成 KRW 建议价与解释；可跨客户脱敏；公式参考价仍由 Stage C 计算。不做向量库与 Kakao。
todos:
  - id: d-model-recall
    content: QuoteDraft AI 字段迁移 + HistoricalQuote 召回/脱敏服务
    status: completed
  - id: d-suggest-api
    content: suggest 服务（Gemini/降级）+ API 与测试
    status: completed
  - id: d-ui
    content: 智能报价台草稿 AI 建议 UI + i18n
    status: completed
  - id: d-docs-verify
    content: 冒烟验证并更新 V6.4 §16.4 Stage D 勾选
    status: completed
isProject: false
---

# Stage D：AI 综合历史生成 KRW 建议草稿

## 拍板口径（已确认）

- **召回 1A**：字段/关键词匹配召回候选 → Gemini 从候选中挑选并写理由（复用 HS AI「候选→JSON 挑选」模式）；**本轮不做**报价 pgvector。
- **数据范围 2B**：可检索 `review_status=approved`，**或**（`pending` 且 `extract_confidence` ∈ {medium, high}）；草稿须标记未人工审风险；对外/草稿说明**脱敏**（不暴露他客公司名、订单号）。
- **入口**：智能报价台（[`/admin-chatbot`](frontend/src/views/admin-chatbot/)），扩展草稿能力；非 Kakao、非业务端客户可见。

## 目标与范围

**做**

- 新增建议价流水线：询价输入 → 历史候选召回 →（可选）Gemini 综合 → 写入 `QuoteDraft` 的 AI 字段 + 仍计算 Stage C `formula_krw`。
- 扩展 [`QuoteDraft`](backend/apps/pricing/models.py)：`ai_suggested_krw`、`ai_confidence`、`ai_rationale`、`ai_payload`（候选摘要/脱敏证据/模型/风险）、`ai_status`（`skipped`/`ok`/`blocked`/`unavailable`）。
- API：`POST /api/pricing/quote-drafts/suggest/`（预览可不落库）与创建/更新草稿时可选 `with_ai=true`。
- UI：草稿页增加「AI 建议」：展示历史参考（脱敏）、公式价、建议价、差异理由、风险；保留提交/审批。
- 阻断：无可用候选、规则冲突、无汇率、规格明显无法匹配时 `ai_status=blocked`，**不产出确定 AI 建议价**；公式价仍可按 C 规则单独计算（若成本/规则/汇率齐全）。
- Gemini 不可用时：降级为「规则排序 Top 候选 + 中位/最近有效 KRW 参考」并标 `ai_status=unavailable`（不假装 LLM）。
- 审计：记录操作者、候选 id 集合、是否跨客户、脱敏前后标记；不写他客明文到对外字段。
- 更新 V6.4 §16.4 Stage D 勾选与 docs 短说明。

**不做**

- 报价向量库 / embedding 批建。
- Kakao / 客户 Bot（Stage E）。
- 自动改加成规则、自动正式报价/订单、运费税模具包装。
- 强制要求 BOM 成本抽取（成本仍可手填 `cost_cny`，与 C 一致）。

## 数据流

```mermaid
flowchart LR
  input[Inquiry_input]
  recall[Keyword_recall_HistoricalQuote]
  gemini[Gemini_JSON_pick]
  formula[QuoteFormulaService]
  draft[QuoteDraft]
  input --> recall --> gemini --> draft
  input --> formula --> draft
```

## 召回与脱敏规则

**候选过滤（2B）**

- `HistoricalQuote` 满足：`review_status=approved` OR (`pending` AND `extract_confidence` in medium/high)
- 优先：同客户（若指定 `customer`）且品名/规格/数量接近；不足则扩到跨客户。
- 匹配：`product_name` / `spec_summary` `icontains` 分词片段 + 可选 qty 相对差阈值；最多取 N（建议 20）进 LLM。

**脱敏（进入 `ai_payload` / UI 展示）**

- 保留：报价 id、品名、规格摘要、qty、币种、单价、报价日、confidence、review_status、是否跨客户布尔。
- 剔除：`customer_folder`、`order_code`、`order_folder`、客户名、OSS 路径等可识别字段。
- 跨客户命中必须 `cross_customer=true` 并记审计。

## AI 综合（Gemini）

- 复用 [`configuredGeminiModel`](backend/apps/common/gemini_translate.py) / HS 风格 JSON mode（参考 [`hs_vectors/services.py`](backend/apps/hs_vectors/services.py) 的 `_generate`）。
- Prompt 输入：询价结构化字段 + 脱敏候选列表 + 已匹配规则 `markup_rate` + 当前 `formula_krw`（若可算）+ 有效汇率。
- 输出 JSON：`suggested_krw`、`confidence`、`selected_quote_ids`、`rationale`、`risks`、`missing_info`。
- **不得**让模型改规则或汇率；建议价可与公式价不同，须解释差异。
- 未配置 API Key / 限流 / 熔断：降级路径，不 500 整页失败。

## 模型与 API 变更

[`QuoteDraft`](backend/apps/pricing/models.py) 增字段（迁移）：

- `ai_suggested_krw` Decimal null
- `ai_confidence` CharField（high/medium/low/none）
- `ai_rationale` Text
- `ai_payload` JSON
- `ai_status` CharField
- 可选 `primary_source_quote` FK（脱敏后仍可对内溯源；列表 Brief 不含完整 payload）

API（管理员）：

- `POST /api/pricing/quote-drafts/suggest/` → `{ formula, ai, candidates_brief }`
- 现有 create/update 增加 `with_ai`；详情返回 AI 字段，列表 Brief 不含大 `ai_payload`

错误码：`PRICING_AI_NO_CANDIDATES`、`PRICING_AI_BLOCKED`、`PRICING_AI_UNAVAILABLE`（另复用 C 的规则/汇率错误码）。

## 前端

- [`AdminChatbotDraftsView.vue`](frontend/src/views/admin-chatbot/AdminChatbotDraftsView.vue)：新建/编辑增加「生成 AI 建议」；结果区并列公式价与建议价、候选条数、风险标签。
- i18n：`adminChatbot.drafts.*` 增补中韩文案。
- 请求封装进 [`frontend/src/api/index.js`](frontend/src/api/index.js)。

## 实现步骤

1. QuoteDraft 字段迁移；`HistoricalQuote` 召回服务 + 脱敏 DTO。
2. `suggestQuoteDraft` 服务：召回 → 公式 → Gemini/降级 → 组装 payload；单测（无候选阻断、脱敏字段、跨客户标记、Gemini mock）。
3. API `suggest` + create/update `with_ai`；权限保持 `IsAdminRole`。
4. 智能报价台草稿 UI + i18n。
5. 开发环境冒烟（有/无 Gemini、无候选）；更新 V6.4 §16.4 与 README。

## 风险与缓解

| 命中面 | 风险 | 缓解 |
|---|---|---|
| A 列表 | ai_payload 膨胀 | 列表不含 payload；候选上限 N |
| B 外部 | Gemini 超时/限流 | 超时、熔断、降级 unavailable |
| D 权限/脱敏 | 跨客户明文泄露 | 脱敏 DTO + 审计；Brief 不带订单号 |
| 数据 | pending 噪声 | 仅 medium/high；UI 标未审风险；鼓励转 approved |
| 业务 | AI 价被当成承诺 | 文案强调须审批；blocked 不产出确定建议价 |

当前 HistoricalQuote ~两千级，关键词召回 + limit 足够，无需本轮向量索引。

## 验收标准

1. 给定品名/规格/成本/类别，在有候选时可返回 `formula_krw` 与 `ai_suggested_krw`（或明确 `unavailable` 降级结果）。
2. 无合格候选或规则/汇率缺失导致无法定价时：AI 为 blocked/相应错误，不静默编造历史。
3. 跨客户候选在响应中无公司名/订单号；含 `cross_customer` 标记。
4. pending+low 不进入召回；pending+medium/high 可进且标风险。
5. 非管理员 403；批准后草稿 AI/公式快照不被规则变更改写（沿用 C）。
6. 未接 Kakao；未建报价向量库；未自动建正式订单。

## 建议的下一步

确认后进入 `feature-implementation`。向量语义召回与 Kakao 另立项。
