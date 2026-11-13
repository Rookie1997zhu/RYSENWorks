---
name: Stage C 报价
overview: Stage C（已拍板 1A+2A）：新建 Admin Chatbot 壳与报价管理子页；落地加成规则版本发布、汇率手填快照、公式校验版报价草稿保存/审批。不含 AI、Kakao、汇率 API、运费税模具包装。
todos:
  - id: c-models
    content: 新建 apps.pricing 模型/迁移与预置规则种子
    status: completed
  - id: c-formula-api
    content: 公式服务、规则匹配、pricing API 与测试
    status: completed
  - id: c-admin-chatbot-ui
    content: Admin Chatbot 壳 + 规则/汇率/草稿页 + i18n
    status: completed
  - id: c-docs-verify
    content: 开发环境验证并更新 V6.4 §16.4 Stage C 勾选
    status: completed
isProject: false
---

# Stage C：Admin Chatbot 加成规则 · 汇率 · 公式草稿

## 拍板口径（已确认）

- **入口 1A**：新建 Admin Chatbot 壳 +「报价管理」子页（加成规则 / 汇率 / 报价草稿）；不混入通用 Console 的 AI 翻译设置。
- **草稿 2A**：公式校验版——手填 CNY 成本 + 匹配已发布加成规则 + 绑定手填汇率快照 → 算出参考 KRW；可保存、审批；不是 Stage D 的 AI 综合建议价。
- **不做**：AI 检索历史（D）、Kakao（E）、汇率 API、运费/税/模具/特殊包装自动计价、自动建正式订单、FAQ/客户绑定/待办完整业务（壳内可留占位，本轮无后端）。

## 目标与范围

**做**

- 新后端域 [backend/apps/pricing/](backend/apps/pricing/)：`PricingRule` + 不可变版本、`ExchangeRateSnapshot`、`QuoteDraft`（含计算快照 JSON）。
- 计算：`formula_krw = cost_cny * (1 + markup_rate) * fx_rate_cny_krw`；缺规则/冲突/无有效汇率则阻断。
- 管理 API：规则 CRUD 与发布；汇率手填；草稿 calculate / 保存 / 审批。
- 前端 `/admin-chatbot`：独立布局与侧栏；概览、价格加成规则、汇率快照、报价草稿；仅管理员可见。
- 预置三条建议规则（单一具体比例）：普通 BOM 建议 38%、PVC 35%、PCB 50%（文档区间仅说明，发布值必须是确定百分比）。
- 更新 V6.4 §16.4 Stage C 勾选与 docs 短说明。

**不做**

- Stage D AI 综合 `HistoricalQuote` 建议价。
- 从 BOM/历史报价自动取成本（可选 `source_quote_id` 仅作链接备注）。
- 完整 Chatbot 运营页（FAQ/绑定/待办）。
- 写入正式 `orders` 或替代 `proformas` 出单。

## 数据流

```mermaid
flowchart LR
  adminUi[AdminChatbot_UI]
  rules[PricingRule_versions]
  fx[ExchangeRateSnapshot]
  calc[QuoteFormulaService]
  draft[QuoteDraft]
  adminUi -->|publish| rules
  adminUi -->|manual_fx| fx
  adminUi -->|calculate_approve| calc
  rules --> calc
  fx --> calc
  calc --> draft
```

## 数据模型（`apps.pricing`）

**PricingRule + PricingRuleVersion**

- 类别：`general_bom` / `pvc` / `pcb`（互斥，不叠加）
- 版本字段：`markup_rate`、`cost_basis`、`priority`、`effective_from/to`、可选 `customer`、`notes`、`version`、`published_at/by`、`change_reason`
- `draft` 可改；`publish` 固化新版本且旧版本只读；新计价只读当前生效集
- 同 category + 同 priority 多条生效 → `PRICING_RULE_CONFLICT`

**ExchangeRateSnapshot**

- `pair=CNY_KRW`（1 CNY = N KRW）、`rate`、`source=manual`、`captured_at`、`business_date`、`is_active`、`created_by`、`notes`
- 新草稿必须绑定 active 快照；本轮不做自动过期日历

**QuoteDraft**

- 输入：`product_name`、`spec_summary`、`qty`、`category`、可选 `customer`、`cost_cny`、`cost_date`、可选 `source_quote`→ archive `HistoricalQuote`
- 钉死快照：`pricing_rule_version`、`markup_rate`、`fx_snapshot`、`fx_rate_cny_krw`、`formula_krw`、`calc_payload`
- 状态：`draft` / `pending_approval` / `approved` / `rejected`；批准后不因规则/汇率变更被改写

## API

挂载于 [backend/config/urls.py](backend/config/urls.py) 的 `api/pricing/`：

- 规则：列表/创建/更新、`POST .../publish/`、`GET .../effective/?category=&customer_id=`
- 汇率：列表/创建、`POST .../{id}/deactivate/`
- 草稿：`POST .../calculate/`（可只预览）、CRUD、`submit` / `approve` / `reject`

权限：与 archive 一致，`IsAuthenticated` + `IsAdminRole`（[backend/apps/common/permissions.py](backend/apps/common/permissions.py)）。可预留 `chatbot.pricing.*` 码，本轮不强制矩阵以免未配置导致不可用。

错误码：`PRICING_RULE_NOT_FOUND`、`PRICING_RULE_CONFLICT`、`PRICING_FX_MISSING`、`PRICING_DRAFT_NOT_EDITABLE`。

## 前端

- 路由组 `/admin-chatbot` + `AdminChatbotLayout.vue`（`meta.admin: true`）
- 侧栏：概览、价格加成规则、汇率快照、报价草稿
- 内部导航入口；客户角色不可见
- 能力：规则筛选/编辑/发布、示例成本预览、汇率录入、草稿计算与审批
- i18n：`adminChatbot.*`；请求封装进 [frontend/src/api/index.js](frontend/src/api/index.js)
- UI 沿用 Console / Element Plus 内部工具密度

## 实现步骤

1. `apps.pricing` 模型 + 迁移 + 预置规则种子；注册 INSTALLED_APPS。
2. `QuoteFormulaService` + 匹配/冲突 + 单测（含 PCB 成本 100 × 1.5 × 汇率 类用例）。
3. DRF ViewSet / 序列化器 / urls。
4. Admin Chatbot 布局与三业务页 + i18n + 入口。
5. migrate 与手工验收；更新 V6.4 §16.4 与 docs 短说明。

## 风险与缓解

| 命中面 | 风险 | 缓解 |
|---|---|---|
| A 列表 | 版本/草稿列表膨胀 | Brief 序列化 + 分页；详情才带 calc_payload |
| D 权限 | 非管理员触达 | IsAdminRole + meta.admin |
| D 数据 | 规则改写历史草稿 | 版本不可变；草稿钉死 version/fx |
| E 前端 | 与 Console 混淆 | 独立 /admin-chatbot 路由与文案 |
| 业务 | BOM 区间被随机取值 | 发布强制单一 markup_rate |

当前规则/草稿量级小，分页即可，无需缓存/搜索引擎。

## 验收标准

1. 管理员可在 Admin Chatbot 增改发布规则；非管理员不可进。
2. 规则修改产生新版本；已有草稿仍引用旧版本数值不变。
3. 有 active 汇率时，给定 cost_cny + category 可算出 formula_krw 并记录 rule/fx 快照。
4. 无规则、冲突、无汇率 → 不产出确定 KRW，返回明确错误码。
5. PCB 50% 不叠加 general_bom。
6. approved 草稿不可再改输入覆盖；状态机正确。
7. 未接 AI、未自动计价附加费、未写正式生产订单。

## 建议的下一步

确认后进入 `feature-implementation`。Stage D 与完整 Chatbot 运营页另立项。
