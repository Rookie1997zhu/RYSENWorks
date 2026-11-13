---
name: ERP Bot WorkBuddy接入
overview: ERP 侧新增可绑定到具体用户的独立 Bot 账号：文件阶段权限可单独配置；业务数据范围跟随绑定用户。@提及由 ERP 实时推送提醒；工作台日报由 WorkBuddy 定时调用 ERP 汇总接口拉取。
todos:
  - id: bot-model-auth
    content: Bot 角色 + BotBinding + Token 鉴权与数据边界（owner 范围）
    status: completed
  - id: bot-file-perms
    content: Bot 阶段文件权限配置与上传/查看卡控
    status: completed
  - id: bot-mention-push
    content: "@提及站内通知后 webhook 实时外推"
    status: completed
  - id: bot-daily-summary
    content: GET bot/daily-summary 复用 attention 汇总
    status: completed
  - id: bot-admin-ui-docs
    content: 绑定/配置 UI + WorkBuddy 对接说明
    status: completed
isProject: false
---

# ERP Bot（WorkBuddy）接入一期

## 已拍板口径

- **1A**：Bot 为独立账号，绑定某业务用户；操作/文件权限按 Bot 自身配置；审计记在 Bot；**订单数据范围 = 绑定用户可见范围**。
- **2C**：`@我` → ERP **实时推送**；每日工作台订单日报 → **WorkBuddy 定时**调用 ERP 汇总 API。

## 目标与范围

**做**
- 新增 Bot 身份与绑定关系（Bot ↔ 绑定用户），支持长期 API Token 鉴权（供 WorkBuddy Skill/连接器调用）。
- Bot **阶段文件查看/上传权限**可单独配置（不简单等于绑定用户角色矩阵）。
- `@` 提及：在现有站内通知之上，向该用户已启用的 Bot 通知通道做实时外推。
- 日报：提供「按绑定用户视角」的工作台订单汇总 API，供 WorkBuddy 每日定时拉取并推送。

**不做（一期）**
- 不在 ERP 内嵌 WorkBuddy 客户端；不实现完整「自然语言管全站」。
- 不把 Bot 做成管理员；不开放删单、改权限、改他人账号等高危能力。
- 不改现有人工角色权限语义；不批量历史回填。
- WorkBuddy 侧 Skill/定时任务配置只给对接说明，不作为本仓库必交付代码（除非后续单独立项）。

```mermaid
flowchart LR
  mention["留言 @用户"] --> erpNotify["ERP 写 Notification"]
  erpNotify --> push["实时外推到 Bot 通知通道"]
  wbCron["WorkBuddy 定时任务"] --> dailyApi["GET bot/daily-summary"]
  dailyApi --> ownerScope["按绑定用户订单范围汇总"]
  dailyApi --> wbPush["WorkBuddy 推送日报"]
  wbSkill["WorkBuddy 调业务 API"] --> botAuth["Bot Token"]
  botAuth --> filePerm["Bot 阶段文件权限"]
  botAuth --> ownerScope
```

## 核心模型与权限

1. **角色**  
   在 [`User.Role`](backend/apps/accounts/models.py) 增加 `bot`（不可登录前台业务菜单为主；仅 API）。

2. **绑定表 `BotBinding`（新）**  
   建议字段：
   - `bot_user`（OneToOne → User role=bot）
   - `owner_user`（FK → 业务用户；一名用户一期默认最多绑 1 个 Bot）
   - `api_token_hash` + 明文仅创建时回显一次
   - `notify_webhook_url`（HTTPS，用于 @ 实时推送；可先支持通用 webhook / 企微机器人 webhook）
   - `mention_notify_enabled` / `daily_summary_enabled`
   - `stage_file_view` / `stage_upload`（JSON 或关联表，按阶段布尔；覆盖 Bot 的文件能力）
   - `is_active`、`created_at`

3. **鉴权与数据边界**  
   - Bot 请求：`Authorization: Bearer <bot_token>`（或独立 Header），解析到 `bot_user` + `BotBinding`。  
   - **读订单/工作台汇总**：`get_queryset` / `getOrderForUser` 按 **owner_user** 生效。  
   - **上传/看阶段文件**：按 Bot 配置的阶段权限，且订单仍须在 owner 可见范围内。  
   - 审计 `actor` = `bot_user`（摘要可带 `on_behalf_of=owner`）。

4. **管理入口（最小）**  
   - 绑定用户本人（或管理员代配）：创建/重置 Token、配 webhook、开关两项能力、勾选阶段文件权限。  
   - 复用控制台风格；i18n 中/韩补齐。

## 特殊能力实现

### A. 有人 @我 → 实时提醒

- 现有链路保留：[`create_mention_notifications`](backend/apps/notifications/services.py) 继续写 `Notification(event_type=mention)`。  
- 在创建 mention 通知成功后 `on_commit`：若被提及用户有 **active + mention_notify_enabled** 的 `BotBinding` 且配置了 webhook，则 POST 精简载荷（订单号、阶段、评论摘要、链接、actor）。  
- 失败只打日志，不阻断留言；可后续加重试队列（一期可用现有 RQ 轻量入队）。  
- **不**要求 WorkBuddy 轮询 @。

### B. 每日工作台订单日报

- 新增 Bot API：例如 `GET /api/bot/daily-summary/`（Token 鉴权）。  
- 实现上复用 [`/api/orders/attention/`](backend/apps/orders/views.py) 的汇总逻辑（`summary`、`stage_backlog`、少量 overdue/soon 列表），**强制以 owner_user 的 queryset 为 base**。  
- 返回结构化 JSON（便于 WorkBuddy 渲染成短日报）；可选 `as_of` 日期。  
- **调度在 WorkBuddy**：每天定时调该接口再推送；ERP 一期不强制自建日报 cron（避免双调度）。

## 实现步骤

1. **迁移与模型**：`bot` 角色、`BotBinding`、Token 哈希存储；权限注册表增加 Bot 可用的只读/上传类 code（若需挂矩阵）。  
2. **鉴权中间件/认证类**：Bot Token → request.user=bot_user，并挂 `request.bot_binding`。  
3. **数据边界改造**：订单列表/详情/attention/附件读取路径识别 Bot，切换为 owner 范围 + Bot 文件权限。  
4. **管理 API + 前端配置页**：绑定、重置 Token、webhook、阶段勾选、两项开关。  
5. **Mention 外推**：接在 `create_mention_notifications` 后。  
6. **Daily summary API** + 薄封装测试。  
7. **对接说明文档**（短）：WorkBuddy 如何配定时任务、如何填 Token/webhook（放 `docs/` 一页即可）。

## 风险与缓解

- **权限越权**：Bot 文件权再宽也不能看到 owner 不可见订单；单测覆盖「绑采购用户则看不到他不可见单」。  
- **Token 泄露**：仅创建/重置时展示一次；支持吊销；HTTPS only。  
- **Webhook 滥用/ SSRF**：仅允许 https；可选域名白名单；超时短、不跟跳转。  
- **@ 推送噪音**：开关默认开、可关；同一评论多 @ 按用户各推一次。  
- **本地 WorkBuddy 关机**：日报依赖 WorkBuddy 定时；文档写明需客户端/云端定时在线。  
- **命中面**：鉴权、文件上传边界、外呼 webhook、列表汇总查询——日报复用 attention，当前订单量级判定无需新分页架构。

## 验收标准

1. 用户可创建绑定自己的 Bot，拿到 Token；重置后旧 Token 失效。  
2. Bot Token 调日报接口，返回的订单范围与绑定用户登录看工作台一致。  
3. Bot 未勾选某阶段文件权时，不能上传/下载该阶段附件；勾选后可以（订单仍须可见）。  
4. 有人在留言 @ 绑定用户 → 站内通知有；同时 webhook 收到一条提及推送（关闭开关则不外推）。  
5. 无 Token / 错 Token / 停用绑定 → 401/403，稳定错误码。  
6. 审计能区分 Bot 操作（actor 为 bot）。

## 建议的下一步

确认本 plan 后按 `feature-implementation` 分期落地：先 Binding+Token+日报 API+Mention webhook，再补管理 UI 与 WorkBuddy 对接说明。
