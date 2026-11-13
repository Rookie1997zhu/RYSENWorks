---
name: Admin 管理端与行为分析
overview: 在现有 ERP 单 SPA 内自建 /console/* 管理端（不用 Django admin），行为分析作为内部模块只服务本系统；覆盖行为看板、登录安全、运行监控、系统配置、操作审计、AI 周报与小程序上报。两批均已实现并上线本地。
todos:
  - id: analytics-backend
    content: 后端 analytics 模块：事件入库、节流、慢请求中间件、日汇总与清理、看板接口
    status: completed
  - id: console-api-layout
    content: 后端 /api/console/* + 前端 ConsoleLayout、路由守卫、中韩 i18n
    status: completed
  - id: batch1-pages
    content: 第一批页面：行为分析、用户与权限（迁入+强制下线）、登录日志、运行监控
    status: completed
  - id: login-security
    content: LoginLog、token_blacklist、auth_revoked_at、RevocableJWTAuthentication
    status: completed
  - id: web-tracker
    content: Web tracker.js：缓冲批量上报、事件类型、隐私与会话、http 拦截动作映射
    status: completed
  - id: batch2-settings-audit
    content: 第二批：系统配置（含 AI Key Fernet）、操作审计、AI 周报、小程序上报
    status: completed
  - id: scheduler-monitor
    content: 日调度：汇总/清理/心跳；监控页健康检查、RQ 重试、单据失败重试、备份时间
    status: completed
  - id: deploy-verify
    content: 迁移、Compose 部署与验收（非 admin 403、客户不上报、强制下线、韩语无残留等）
    status: completed
isProject: false
---

# Admin 管理端与行为分析

日期：2026-09-23  
状态：已 build（2026-09-23，两批均已上线本地）  
源文档：[docs/Admin管理端与行为分析_方案_2026.9.23.md](../../docs/Admin管理端与行为分析_方案_2026.9.23.md)  
替代：已废弃的 [docs/行为分析产品_技术方案_2026.9.21.md](../../docs/行为分析产品_技术方案_2026.9.21.md)

## 目标与范围

### 做

- 行为分析作为 ERP 内部模块（`backend/apps/analytics`），只服务本系统；上报复用现有 JWT，不做 SDK、不做多项目、不做写入 key。
- Admin 管理端在现有前端 SPA 内新增 `/console/*` 与独立布局 `ConsoleLayout.vue`，懒加载分包；Compose 与 Caddy 不改。
- 自建 DRF `/api/console/*`（`IsAdminRole`）+ Vue 页面；**不使用 Django 自带 admin** 作为功能入口，现有 `/admin/` 保持原样。
- 只有 `role == 'admin'` 可进 Console；客户角色不采集、不可进入。
- 约 11 用户规模：事件直接 `bulk_create` 写 PostgreSQL，不引入事件队列、分区表或 ClickHouse；保留期靠每日清理。

### 不做

- 独立行为分析产品、多租户写入 key、ClickHouse / 专用消息队列。
- 改造业务端主布局为 Admin；非 admin 开放 Console。
- 采集输入内容、业务数值、客户账号行为。

## 功能清单

| 菜单 | 批次 | 内容 |
|---|---|---|
| 行为分析 | 第一批 | 今日与区间统计卡片、趋势、页面/操作/搜索词/接口/错误/狂点/用户/终端排行、事件明细 |
| 用户与权限 | 第一批 | 原「人员权限」页迁入；业务端 `/users` 重定向；新增「强制下线」 |
| 登录日志 | 第一批 | 成功/失败、失败原因、IP、UA、端、方式（密码/微信/微信绑定） |
| 运行监控 | 第一批 | 数据库、Redis、PDF 转换、对象存储、定时调度心跳；RQ 队列与 Worker；失败任务重新入队；PI/BOM/出货单据生成失败重试；最近备份时间 |
| 系统配置 | 第二批 | 提醒参数、公司抬头（CompanyProfile）、运费表（FreightRate）、节假日同步、AI 服务 |
| 操作审计 | 第二批 | 交期、数量、单价、角色等敏感字段的前后值与操作人（路线图 7.2） |
| AI 周报 | 第二批 | 每周一份使用与异常摘要，只喂每日汇总，不喂原始事件 |
| 小程序上报 | 第二批 | 页面浏览、接口异常、错误（无 DOM，不做狂点） |

## 架构关系

```mermaid
flowchart TB
  WebTracker["Web tracker.js"] -->|POST JWT| Ingest["/api/analytics/events/"]
  MiniTracker["小程序 tracker"] -->|POST JWT| Ingest
  Middleware["ServerRequestMonitorMiddleware"] -->|慢请求/5xx| PG[(PostgreSQL)]
  Ingest --> PG
  Scheduler["run_daily_scheduler"] -->|rollup + 清理| PG
  ConsoleUI["/console/* Vue"] -->|IsAdminRole| ConsoleAPI["/api/console/*"]
  ConsoleAPI --> PG
  ConsoleAPI --> Redis[(Redis/RQ)]
```

## 行为分析

### 采集（`frontend/src/utils/tracker.js`）

- 内存缓冲：满 20 条或每 10 秒批量发送；页面隐藏/关闭用 `fetch keepalive`（`sendBeacon` 无法带 `Authorization`）。
- 事件类型：`pageview`、`page_stay`（去除隐藏时间）、`action`、`search`、`api`、`error`、`rage_click`。
- 页面以路由模板记录（如 `/orders/:id`），不带具体 id。
- 接口只报 4xx 与网络错误；慢请求与 5xx 由服务端中间件记，避免重复。401 不报。
- 关键动作由 `http.js` 拦截器按 URL 自动映射：新建订单、推进/回退阶段、上传附件、留言、新建与生成 PI/BOM/出货单据、库存调整。
- 狂点：同一元素 1 秒内点击 ≥ 3 次。
- 隐私：点击目标只取 `data-track`、`aria-label` 或按钮/链接文案；其他只记标签名与 class；客户与未登录完全不采集。
- 会话：`sessionStorage` 会话 id，空闲 30 分钟换新。

### 服务端

- `POST /api/analytics/events/`：`IsAuthenticated` + `IsNotCustomerRole`；单批 ≤ 50；`meta` ≤ 2KB；节流 `analytics_ingest`（默认 240/min，`ANALYTICS_INGEST_RATE` 可调）。用户与角色以服务端登录态为准，前端不能提交 `server_*`。
- `ServerRequestMonitorMiddleware`：只记 `/api/` 下耗时 ≥ `ANALYTICS_SLOW_REQUEST_MS`（默认 1000）或 5xx；排除 `/api/analytics/` 与 `/api/health/`；记录失败只打日志。
- 未处理异常记完整堆栈，并把摘要带入 `server_error` 事件。
- 看板：`/api/console/analytics/overview/`、`rankings/`、`events/`。历史读 `BehaviorDailyStat`；今天（及昨天未汇总时）实时算。

### 定时任务（`run_daily_scheduler`）

- 在 `REMINDER_RUN_AT` 依次：交期提醒、行为汇总（重算昨天并补齐近 7 天缺失）、清理 `ANALYTICS_EVENT_RETENTION_DAYS`（默认 180）天前原始事件；各任务独立捕获异常。
- 汇总按天「先删后写」，重复执行结果不变。手工：`python manage.py rollup_behavior_stats --days 30`。
- 调度每 5 分钟写心跳与各任务最近结果，供运行监控判断存活。

## 登录安全

- `LoginLog`：密码 / 微信登录 / 微信绑定的成功与失败；IP 取 `X-Forwarded-For` 第一跳。
- 启用 `rest_framework_simplejwt.token_blacklist`。
- `User.auth_revoked_at`：停用或「强制下线」时写入，并拉黑该用户未过期 refresh token。
- `RevocableJWTAuthentication`：`iat`（秒）不晚于 `auth_revoked_at` 的 access 一律 401；刷新接口同样校验。
- 补齐：强制下线后现有 access 失效，以及停用后 refresh 不能再换新。吊销同一秒内重登可能被拒，重试即可。

## 运行监控

- 健康检查每项独立超时 3 秒、独立报错。
- 失败任务：按队列列最近 50 条，可重新入队。
- 单据生成失败：汇总 PI/BOM/出货 `generation_status = failed`，重试置 `pending` 并入队；非失败返回 409。
- 备份：只读挂载 `/backups/<时间戳>/` 与 `/backups/weekly/<时间戳>/`，显示最近一份；超过 36 小时标红。

## 第二批设计约束

- **系统配置**：库内配置优先，`.env` 作兜底；提醒参数从配置服务读，调度每轮重读执行时间。
- **AI Key**：Console「系统配置 → AI 服务」填写；Fernet 加密入库（密钥由 `SECRET_KEY` 派生）；接口只回显掩码，空值保持原 Key；未配置时回落 `GEMINI_API_KEY`；留言翻译与周报共用读取逻辑。Key 不进日志、错误响应、前端本地存储。**轮换 `SECRET_KEY` 后需重填 AI Key。**
- **AI 周报**：未启用或无有效 Key 时跳过并打日志；复用 Gemini 翻译超时范式。
- **操作审计**：`recordAudit` 统一写变更前后值与操作人，只记敏感字段。

## 实现步骤（留底对照）

1. 后端：`analytics` 模型/迁移/入库/节流/中间件/rollup 命令与日调度钩子。
2. 后端：`accounts` 登录安全（LoginLog、`auth_revoked_at`、可吊销 JWT、blacklist）。
3. 后端：`console` 应用与 `/api/console/*`（分析看板、登录日志、监控、用户强制下线）。
4. 前端：`ConsoleLayout`、路由、守卫、第一批页面与 `tracker.js`。
5. 第二批：系统配置服务 + AI Key 加密、审计模块、周报、小程序 tracker。
6. 迁移部署：`analytics.0001`、`accounts.0006`、`token_blacklist`；backend 启动自动 migrate。
7. 验收对照下方清单。

## 部署

```bash
docker compose up -d --build backend worker scheduler
# 前端：重新 build 后重建 frontend 镜像
docker compose up -d --build frontend
```

## 验收标准

1. admin 登录后可进 `/console`；非 admin 访问 `/console/*` 被重定向，接口 403。
2. 普通员工操作一轮后，看板 1 分钟内出现页面浏览、操作与接口数据。
3. 客户账号全程无 `/api/analytics/events/` 请求。
4. 人为前端异常与后端 500 均出现在看板错误数据中，采集不影响页面。
5. 停用或强制下线后，该账号现有 token 下一次请求即 401。
6. 登录失败 3 次在登录日志可见 IP 与时间。
7. RQ 失败任务可在 Console 查看并重新入队。
8. 汇总重复执行两次统计不翻倍；180 天前原始事件被清理。
9. 切换韩语后 Console 无中文残留。

## 合规

员工手册补一句「系统记录操作行为用于改进」。不采集输入内容、不采集客户账号。

## 关键落点（实现后）

| 区域 | 路径 |
|---|---|
| 行为分析 | `backend/apps/analytics/` |
| Console API | `backend/apps/console/` |
| 审计 | `backend/apps/audit/` |
| 登录安全 | `backend/apps/accounts/security.py`、`authentication.py`、迁移 `0006` |
| 权限/配置公共 | `backend/apps/common/`（含后续角色矩阵等） |
| Web Console | `frontend/src/views/console/` |
| Web 采集 | `frontend/src/utils/tracker.js` |
| 小程序采集 | `miniapp/src/utils/tracker.js` |

## 关联

- 后续在 Console「用户与权限」上扩展的按角色功能勾选：见 [角色功能权限矩阵_2026.9.23.plan.md](角色功能权限矩阵_2026.9.23.plan.md)。
