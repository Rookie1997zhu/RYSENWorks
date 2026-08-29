---
name: 小程序第三版订阅消息
overview: 第三版为小程序接入微信订阅消息，把留言、上传附件、阶段推进三类事件推到员工手机微信，授权入口同时放在订单列表自动尝试与「我的」页手动开启，推送范围为除操作者外所有已绑定微信的在职员工。
todos:
  - id: mp3-model
    content: 新增 WechatSubscribeGrant 模型与迁移，并在 admin 注册便于排查额度
    status: completed
  - id: mp3-wechat-client
    content: 封装 stable access_token 缓存与订阅消息发送，含字段裁剪与错误码分支
    status: completed
  - id: mp3-task-hook
    content: 新增 notify 队列推送任务，并在 create_notification 中用 on_commit 挂钩三类事件
    status: completed
  - id: mp3-subscribe-api
    content: 实现订阅模板查询与授权上报接口，含未绑定与非法 key 校验
    status: completed
  - id: mp3-config
    content: 补齐 settings 模板 ID 与页面配置、.env.example 占位，worker 同时消费 pdf 与 notify
    status: completed
  - id: mp3-miniapp
    content: 「我的」页新增开启消息提醒与剩余次数展示，订单列表进入时自动尝试授权，补齐中韩文案
    status: completed
  - id: mp3-verify
    content: 补后端订阅测试、构建小程序并做双账号真机推送联调
    status: completed
isProject: false
---

# 小程序第三版（微信订阅消息推送）

## 目标与范围

**目标**：员工不打开小程序也能在手机微信收到 ERP 事件提醒。

**做**

- 三类事件推送：留言（comment）、上传附件（upload）、阶段推进（advance）
- 推送范围：**所有已绑定微信且在职的员工，排除操作者本人**
- 授权入口两处：**进入订单列表自动尝试一次** + **「我的」页手动「开启消息提醒」**
- 点击推送消息跳转到对应订单详情页
- 后端异步发送，失败不影响主业务流程

**不做（本版明确砍掉）**

- 回档（rollback）事件推送
- 长期订阅消息（需额外类目资质，本版只做一次性订阅）
- 公众号模板消息、短信、邮件
- 按角色或按订单维度精细化订阅设置
- PC 前端任何改动
- 在订单详情、通知页等其他页面弹授权（仅订单列表与「我的」两处）

## 微信一次性订阅的核心约束

一次性订阅是**按次消耗**的：用户点一次「允许」，每个模板只积累 **1 条**发送额度，发完即止。因此必须在后端记账，并在「我的」页向用户展示剩余次数，提示需要再次授权。

```mermaid
sequenceDiagram
  participant MP as MiniApp
  participant API as DjangoAPI
  participant WX as WeChatServer
  participant U as UserWeChat

  MP->>API: GET 订阅模板与剩余次数
  API-->>MP: templates 含 template_id remaining
  Note over MP: 进订单列表自动尝试 或 我的页手动点击
  MP->>MP: wx.requestSubscribeMessage 三个模板
  MP->>API: POST 上报已接受的模板 key
  API->>API: 每个模板 remaining 加一

  Note over API: 业务事件发生
  API->>API: create_notification 后 on_commit 入队
  API->>WX: 取 stable access_token
  API->>WX: message subscribe send 逐个 openid
  API->>API: remaining 减一
  WX-->>U: 手机微信服务通知
```

## 需要你在微信公众平台先做的事

小程序后台 → 订阅消息 → 新建模板，建三个模板，**关键词必须按下表顺序选择**，否则后端字段名对不上：

- 留言提醒：订单编号（character_string1）、订单名称（thing2）、留言人（name3）、留言内容（thing4）
- 附件上传提醒：订单编号（character_string1）、文件名称（thing2）、上传人（name3）、上传时间（time4）
- 阶段推进提醒：订单编号（character_string1）、订单名称（thing2）、完成阶段（phrase3）、推进时间（time4）

建好后把三个模板 ID 填到服务器 `.env`。若某个模板 ID 未配置，后端会自动跳过该类推送，不报错。

## 实现步骤

### 1. 订阅额度模型

在 [backend/apps/notifications/models.py](backend/apps/notifications/models.py) 新增：

```python
class WechatSubscribeGrant(models.Model):
    class TemplateKey(models.TextChoices):
        COMMENT = "comment", "留言"
        UPLOAD = "upload", "上传附件"
        ADVANCE = "advance", "推进阶段"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                             related_name="wechat_subscribe_grants")
    template_key = models.CharField(max_length=20, choices=TemplateKey.choices)
    remaining = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("user", "template_key")
```

生成迁移 `apps/notifications/migrations/0005_wechatsubscribegrant.py`（现有最大编号为 `0004_performance_indexes.py`）。在 [backend/apps/notifications/admin.py](backend/apps/notifications/admin.py) 注册，便于排查额度。

### 2. 微信服务端能力封装

新建 `backend/apps/notifications/wechat_subscribe.py`：

- `get_stable_access_token()`：调用 `https://api.weixin.qq.com/cgi-bin/stable_token`，结果写入 Django cache（key `wechat:stable_token`，TTL 取返回 `expires_in` 减 300 秒缓冲）。用 stable_token 而非 `cgi-bin/token`，避免与其他调用互相顶掉。
- `send_subscribe_message(openid, template_id, page, data)`：POST `https://api.weixin.qq.com/cgi-bin/message/subscribe/send`，返回 `(ok, errcode, errmsg)`。
- 错误分支：`43101`（用户未订阅或已拒绝）→ 把该 `(user, template_key)` 的 `remaining` 归零；`40001/42001`（token 失效）→ 清缓存并重试一次；其余记 `logger.warning` 带 openid 后四位、template_key、errcode。
- 复用 [backend/apps/accounts/wechat.py](backend/apps/accounts/wechat.py) 的 `urllib` + `WechatApiError` 风格，不引入新依赖。

字段裁剪工具同文件内实现：`thing` 截断到 20 字符、`phrase` 截断到 5 字符、`character_string` 截断到 32 字符、`time` 格式化为 `2026年8月26日 15:30`。留言内容需先去标签，在 [backend/apps/common/html_sanitize.py](backend/apps/common/html_sanitize.py) 新增 `strip_html_to_text(html)`（复用现有正则思路）。

### 3. 推送任务与事件钩子

新建 `backend/apps/notifications/tasks.py`：

- `push_subscribe_message(notification_id)`：加载 `Notification`，按 `event_type` 选模板与字段组装，收件人为

```python
User.objects.filter(is_active=True, wechat_binding__isnull=False).exclude(pk=notification.actor_id)
```

  再逐人检查 `WechatSubscribeGrant.remaining > 0`，用 `select_for_update` + `F("remaining") - 1` 原子扣减后再发送；发送失败不回补（避免重复扣减风险，日志记录）。
- `enqueue_subscribe_push(notification_id)`：`django_rq.get_queue("notify").enqueue(..., retry=Retry(max=2, interval=[10, 30]))`，与 [backend/apps/orders/tasks.py](backend/apps/orders/tasks.py) 现有写法一致。

在 [backend/apps/notifications/services.py](backend/apps/notifications/services.py) 的 `create_notification` 末尾挂钩：

```python
if event_type in ("comment", "upload", "advance"):
    transaction.on_commit(lambda: enqueue_subscribe_push(notification.pk))
```

必须走 `on_commit`，因为 [backend/apps/orders/views.py](backend/apps/orders/views.py) 多处在 `transaction.atomic()` 内调用它。

`page` 统一为 `pages/order-detail/index?id=<order_id>`。

### 4. 订阅接口

新建 `backend/apps/notifications/subscribe_views.py`，在 [backend/apps/notifications/urls.py](backend/apps/notifications/urls.py) 注册：

- `GET /api/notifications/wechat/subscribe/` → `data.templates` 为 `[{ key, template_id, remaining }]`，仅返回已配置 template_id 的项，供小程序传给 `wx.requestSubscribeMessage`
- `POST /api/notifications/wechat/subscribe/` → body `{ accepted: ["comment", "upload", "advance"] }`，对每个合法 key 做 `get_or_create` 后 `remaining = F("remaining") + 1`，返回更新后的 templates

校验：未在 `TemplateKey` 中的 key 返回 `VALIDATION_ERROR`；用户未绑定微信返回 `WECHAT_NOT_BOUND`(400)。响应遵循现有 `ok` / `fail` 统一包。

### 5. 配置与编排

- [backend/config/settings.py](backend/config/settings.py)：新增 `WECHAT_SUBSCRIBE_TMPL_COMMENT`、`WECHAT_SUBSCRIBE_TMPL_UPLOAD`、`WECHAT_SUBSCRIBE_TMPL_ADVANCE`、`WECHAT_SUBSCRIBE_PAGE`（默认 `pages/order-detail/index`）、`WECHAT_SUBSCRIBE_TIMEOUT`（默认 10）；`RQ_QUEUES` 增加 `notify` 队列（Redis DB 2，与 `pdf` 同库不同队列名）。
- [.env.example](.env.example)：补齐三个模板 ID 占位与说明注释。
- [docker-compose.yml](docker-compose.yml)：worker 入口改为 `["python", "manage.py", "rqworker", "pdf", "notify"]`，单 worker 同时消费两个队列，不新增容器。

### 6. 小程序两处授权入口

- [miniapp/src/api/index.js](miniapp/src/api/index.js) 新增 `wechatSubscribeTemplatesApi()` 与 `wechatSubscribeReportApi(accepted)`。
- 新建 `miniapp/src/utils/subscribe.js`，把授权流程收敛为一个可复用函数 `requestSubscribe({ silent })`：取模板 → `wx.requestSubscribeMessage({ tmplIds })` → 挑出结果为 `accept` 的模板 key → 上报后端 → 返回最新 templates。`silent` 为真时不弹 toast，供订单列表静默使用。
- [miniapp/src/pages/profile/index.vue](miniapp/src/pages/profile/index.vue) 新增卡片：「开启消息提醒」按钮 + 三类提醒各自剩余次数，点击调用 `requestSubscribe({ silent: false })` 后刷新剩余次数。
- [miniapp/src/pages/orders/index.vue](miniapp/src/pages/orders/index.vue) 的 `onShow` 里自动尝试：仅当**存在任一模板剩余次数为 0** 时调用 `requestSubscribe({ silent: true })`；用模块级布尔标记保证**每次小程序冷启动最多尝试一次**，避免频繁打扰；失败或用户拒绝一律静默，不显示错误 toast。
- 用户在系统设置里关闭了订阅入口时（`requestSubscribeMessage` 返回 `errCode` 20004）在「我的」页给出明确提示文案，引导去微信设置里打开；订单列表侧静默忽略。
- 未绑定微信时两处都不发起授权：「我的」页按钮置灰并提示需先绑定，订单列表直接跳过。
- [miniapp/src/i18n/zh-CN.js](miniapp/src/i18n/zh-CN.js) 与 [miniapp/src/i18n/ko-KR.js](miniapp/src/i18n/ko-KR.js) 成对新增 `profile.notifyTitle` / `notifyEnable` / `notifyRemaining` / `notifyComment` / `notifyUpload` / `notifyAdvance` / `notifyEnabled` / `notifyRejected` / `notifyBanned` / `notifyNotConfigured` / `notifyNeedBind`。

### 7. 验证

- 后端新增 `backend/apps/notifications/tests_subscribe.py`：覆盖额度累加、额度为 0 时不发送、排除操作者、43101 归零，微信 HTTP 调用用 `unittest.mock.patch` 打桩。
- `docker compose up -d --build backend worker` 后确认 worker 日志同时监听 `pdf` 与 `notify`。
- `npm run build:mp-weixin` 通过。
- 真机联调：A 账号在「我的」点开启提醒，B 账号发一条留言，A 手机微信应收到服务通知并可点进订单详情。

## 风险与缓解

- **一次性订阅额度用完后静默不推**：这是微信机制，无法绕过。缓解：「我的」页明确展示每类剩余次数，进入订单列表自动补授权，推送消息本身也提示可再次开启；不伪装成长期订阅。
- **自动弹窗骚扰用户**：进入订单列表就弹授权容易反感。缓解：仅在有模板额度为 0 时才弹，且每次冷启动最多一次，用户拒绝后本次启动内不再打扰。
- **模板关键词与代码字段不匹配**：缓解：本方案固定字段约定并在上文列出建模板的选择顺序；后端对 `47003`（参数不匹配）单独记日志便于定位。
- **字段超长被微信拒收**：`thing` 20 字符、`phrase` 5 字符限制严格。缓解：统一走裁剪工具，留言先去 HTML 标签再截断。
- **access_token 并发刷新**：缓解：用 `stable_token` 接口并缓存，天然容忍并发；token 失效错误码触发清缓存重试一次。
- **推送放大**：绑定人数增长后单事件会产生 N 次微信调用。缓解：放在独立 `notify` 队列异步执行，单条失败不影响其他收件人与主业务；`retry` 上限 2 次。
- **Secret 泄露风险**：缓解：模板 ID 与 AppSecret 只存服务器 `.env`，不写入 miniapp 代码，不提交仓库。

## 验收标准

1. 「我的」页显示三类提醒的剩余次数，未绑定微信时按钮不可用并提示需先绑定。
2. 点击「开启消息提醒」后微信弹出三个模板的订阅授权弹窗；全部允许后三类剩余次数各加 1。
3. 用户在弹窗中拒绝某个模板，则该模板剩余次数不增加，其余不受影响。
3.1 首次进入订单列表自动弹出一次授权；在同一次冷启动内再次进入订单列表不再重复弹窗。
3.2 三类剩余次数均大于 0 时，进入订单列表不弹窗。
3.3 订单列表自动授权被拒绝或出错时无任何错误提示，订单列表功能不受影响。
4. B 账号发留言后，A（已授权且剩余大于 0）手机微信收到留言提醒，内容含订单编号、订单名称、留言人、留言摘要。
5. 操作者本人不会收到自己触发的推送。
6. 剩余次数为 0 的用户不会收到推送，且后端日志中无异常堆栈。
7. 点击微信服务通知能打开小程序并直达对应订单详情页。
8. 上传附件与阶段推进各能触发对应模板推送，字段与第 4 条同样完整。
9. 回档（rollback）不产生任何微信推送。
10. 三个模板 ID 全部留空时，业务操作全部正常，仅不发送推送，日志为 info 级说明未配置。
11. 微信接口超时或返回错误时，留言、上传、推进这些主业务操作仍然成功返回。
12. 切换韩语后「我的」页新增文案无中文残留、无 key 名裸露。
13. `python manage.py test apps.notifications` 通过；`npm run build:mp-weixin` 构建成功。
14. worker 容器日志显示同时监听 `pdf` 与 `notify` 队列。

## 下一步

确认方案后进入 `feature-implementation`，按 1 到 7 顺序编码；涉及模型迁移的第 1 步先对照 `backend-migration-and-model`，接口部分对照 `backend-feature-guide`，收尾用 `review-harness` 与 `self-check-after-change`。