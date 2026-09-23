# Admin 管理端与行为分析模块

日期：2026 年 9 月 23 日
状态：已完成 2026-09-23，两批均已上线本地环境（替代已废弃的《行为分析产品_技术方案_2026.9.21》）

## 一、定位

- 行为分析是 ERP 的内部模块（`backend/apps/analytics`），只服务本系统，不做 SDK、不做多项目、不做写入 key；上报复用现有 JWT 登录态。
- Admin 管理端在现有前端单 SPA 内新增 `/console/*` 路由组与独立布局 `ConsoleLayout.vue`，懒加载分包；Compose 与 Caddy 不改。
- **不使用 Django 自带 admin**：所有管理功能都由自建 DRF 接口 `/api/console/*`（`IsAdminRole`）加 Vue 页面实现。现有 `/admin/` 保持原样，不作为任何功能入口。
- 只有 `role == 'admin'` 可进入 Console；客户角色不采集、不可进入。
- 当前规模（约 11 个用户）下，事件直接 `bulk_create` 写 PostgreSQL，不引入事件队列、分区表或 ClickHouse，保留期靠每日清理保证。

## 二、功能清单

| 菜单 | 批次 | 内容 |
|---|---|---|
| 行为分析 | 第一批 | 今日与区间统计卡片、趋势、页面/操作/搜索词/接口/错误/狂点/用户/终端排行、事件明细 |
| 用户与权限 | 第一批 | 原「人员权限」页迁入；业务端 `/users` 重定向；新增「强制下线」 |
| 登录日志 | 第一批 | 成功/失败、失败原因、IP、UA、端、方式（密码/微信/微信绑定） |
| 运行监控 | 第一批 | 数据库、Redis、PDF 转换、对象存储、定时调度心跳；RQ 队列与 Worker；失败任务重新入队；PI/BOM/出货单据生成失败重试；最近备份时间 |
| 系统配置 | 第二批 | 提醒参数、公司抬头（CompanyProfile）、运费表（FreightRate）、节假日同步、AI 服务 |
| 操作审计 | 第二批 | 交期、数量、单价、角色等敏感字段的前后值与操作人（即路线图 7.2） |
| AI 周报 | 第二批 | 每周一份使用与异常摘要，只喂每日汇总数据，不喂原始事件 |
| 小程序上报 | 第二批 | 页面浏览、接口异常、错误（无 DOM 能力，不做狂点） |

## 三、行为分析

### 采集（`frontend/src/utils/tracker.js`）

- 内存缓冲，满 20 条或每 10 秒批量发送；页面隐藏或关闭时用 `fetch keepalive` 发送（`sendBeacon` 无法携带 `Authorization` 头）。
- 事件类型：`pageview`、`page_stay`（去除页面隐藏时间）、`action`、`search`、`api`、`error`、`rage_click`。
- 页面以路由模板记录（如 `/orders/:id`），不带具体 id。
- 接口事件只报 4xx 与网络错误；慢请求与 5xx 由服务端中间件记录，避免重复计数。401 不报（令牌过期属正常流程）。
- 关键动作由 `http.js` 拦截器按 URL 自动映射：新建订单、推进/回退阶段、上传附件、留言、新建与生成 PI/BOM/出货单据、库存调整。
- 狂点：同一元素 1 秒内点击 3 次及以上。
- 隐私：点击目标只取 `data-track`、`aria-label` 或按钮/链接文案，其他元素只记标签名与 class，不采集输入内容与业务数值；客户角色和未登录状态完全不采集。
- 会话：`sessionStorage` 保存会话 id，空闲 30 分钟后换新。

### 服务端

- `POST /api/analytics/events/`：`IsAuthenticated` + `IsNotCustomerRole`，单批 ≤ 50 条，`meta` ≤ 2KB，节流 `analytics_ingest`（默认 240/min，可用 `ANALYTICS_INGEST_RATE` 调整）。用户与角色以服务端登录态为准，前端不能提交 `server_*` 类型。
- `ServerRequestMonitorMiddleware`：只记录 `/api/` 下耗时 ≥ `ANALYTICS_SLOW_REQUEST_MS`（默认 1000）或 5xx 的请求；排除 `/api/analytics/` 与 `/api/health/`；记录失败只打日志，不影响请求本身。
- 未处理异常现在会记录完整堆栈日志，并把异常摘要带入 `server_error` 事件。
- 看板接口：`/api/console/analytics/overview/`、`rankings/`、`events/`。历史日期读 `BehaviorDailyStat`，今天（以及昨天尚未汇总时）实时计算。

### 定时任务（`run_daily_scheduler`）

- 每日在 `REMINDER_RUN_AT` 依次执行：交期提醒、行为汇总（重算昨天并补齐近 7 天缺失日期）、清理 `ANALYTICS_EVENT_RETENTION_DAYS`（默认 180）天前的原始事件。各任务独立捕获异常，一个失败不影响其余。
- 汇总按天「先删后写」，重复执行结果不变。手工重算：`python manage.py rollup_behavior_stats --days 30`。
- 调度循环每 5 分钟写一次心跳到缓存，并记录每个任务的最近一次执行结果，Console 运行监控据此判断调度是否存活。

## 四、登录安全

- 新增 `LoginLog`，记录密码登录、微信登录、微信绑定的成功与失败。IP 取 `X-Forwarded-For` 第一跳（Caddy 是唯一入口）。
- 启用 `rest_framework_simplejwt.token_blacklist`。
- `User.auth_revoked_at`：停用账号或管理员「强制下线」时写入当前时间，并把该用户所有未过期的 refresh token 拉黑。
- 默认认证类改为 `RevocableJWTAuthentication`：签发时间（iat，秒级）不晚于 `auth_revoked_at` 的 access token 一律 401；刷新接口同样校验，覆盖黑名单启用前签发的旧 refresh token。
- 说明：simplejwt 本身已拒绝停用账号的 access token；本次补上的是「强制下线」和「停用后 refresh token 不能再换新」。在吊销的同一秒内重新登录会被拒，重试即可。

## 五、运行监控

- 健康检查每项独立超时（3 秒）、独立报错，一项失败不会让整页空白。
- 失败任务：按队列列出最近 50 条，可重新入队。
- 单据生成失败：汇总 PI、BOM、出货单据中 `generation_status = failed` 的记录，重试时置为 `pending` 并重新入队；非失败状态返回 409。
- 备份：读取只读挂载的 `/backups/<时间戳>/` 与 `/backups/weekly/<时间戳>/`，显示最近一份的时间与文件；超过 36 小时标红。

## 六、第二批设计约束

- **系统配置**：库内配置优先，`.env` 作兜底默认值。提醒参数改为从配置服务读取，调度循环每轮重新读取执行时间。
- **AI 服务 Key**：由管理员在「系统配置 → AI 服务」填写，Fernet 加密入库（密钥由 `SECRET_KEY` 派生），接口只回显掩码，提交空值表示保持原 Key。未在 Console 配置时回落到 `.env` 的 `GEMINI_API_KEY`，留言翻译与周报共用同一套读取逻辑。Key 不进日志、不进错误响应、不进前端本地存储，仅管理员可读写。**轮换 `SECRET_KEY` 后需重新填写 AI Key。**
- **AI 周报**：未启用或无有效 Key 时跳过并打日志；复用 Gemini 翻译的超时范式。
- **操作审计**：`recordAudit` 统一写入，记录变更前后值与操作人，只记敏感字段。

## 七、部署

```bash
docker compose up -d --build backend worker scheduler
# 前端：重新 build 后重建 frontend 镜像
docker compose up -d --build frontend
```

新增迁移：`analytics.0001`、`accounts.0006`、`token_blacklist` 自带迁移；backend 启动时自动执行 migrate。

## 八、验收标准

1. admin 登录后可进入 `/console`；非 admin 访问 `/console/*` 被重定向，接口返回 403。
2. 普通员工操作一轮后，看板 1 分钟内出现对应页面浏览、操作事件与接口数据。
3. 客户账号登录全程网络面板无 `/api/analytics/events/` 请求。
4. 人为抛出前端异常与后端 500，均出现在看板错误数据中，页面不受采集影响。
5. 停用账号或强制下线后，该账号现有 token 下一次请求即 401。
6. 登录失败 3 次在登录日志中可见 IP 与时间。
7. RQ 失败任务可在 Console 查看并重新入队。
8. 汇总任务重复执行两次统计不翻倍；180 天前原始事件被清理。
9. 切换韩语后 Console 无中文残留。

## 九、合规

员工手册补一句「系统记录操作行为用于改进」。不采集输入内容、不采集客户账号。
