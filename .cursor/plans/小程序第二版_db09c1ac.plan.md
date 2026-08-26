---
name: 小程序第二版
overview: 小程序第二版新增阶段附件查看/上传、通知中心、阶段推进/回档，全部复用现有 Django 接口，后端零改动。
todos:
  - id: mp2-infra
    content: 基础设施：http.js 增加 uploadFile 封装、新增 utils/permissions.js 与 utils/fileKind.js、api/index.js 补齐附件/通知/推进接口
    status: completed
  - id: mp2-i18n
    content: 补齐 attachments / notifications / orderDetail 新增文案的中韩 i18n key
    status: completed
  - id: mp2-attachments-view
    content: 详情页新增附件卡片：阶段切换、只读列表、审核徽标、图片与 Office/PDF 预览分支
    status: completed
  - id: mp2-upload
    content: 上传能力：非图片文件进 panel 区、图片经 rich-media 转为图片留言，按角色显隐与 20MB 限制
    status: completed
  - id: mp2-stage-actions
    content: 阶段推进与回档按钮：权限显隐、二次确认、错误码文案映射、成功后刷新
    status: completed
  - id: mp2-notifications
    content: 新增通知中心页并注册路由，订单列表加铃铛入口与未读数
    status: completed
  - id: mp2-verify
    content: 构建 mp-weixin 并用 admin 与非 admin 账号联调四条主链路自检
    status: completed
isProject: false
---

# 小程序第二版（附件 + 通知 + 推进）

## 目标与范围

**目标**：在已跑通的第一版（登录、订单、留言、翻译）基础上，让外出员工能在手机上看附件、传文件、收通知、推阶段。

**做**

- A 阶段附件只读查看与预览（图片、Office、PDF）
- B 通知中心页（分页列表、标记已读、跳订单）
- C 上传：非图片文件进阶段文件区；图片作为图片留言发出
- D 阶段推进 / 回档（按角色显隐 + 二次确认）

**不做（本版明确砍掉）**

- 文件夹层级导航、创建/重命名/移动/删除文件夹
- 附件删除、附件审核（审核仅 admin，留在 PC）
- 订单新建/编辑/删除、库存、客户产品管理、排产日历
- 订阅消息推送（需另申请模板，单独立项）
- 后端任何代码改动

## 关键契约（已核对）

阶段取值：`order` `purchase` `warehouse` `production`（`done` 仅为进度展示，非有效阶段）。

- 附件列表：`GET /api/orders/{id}/stages/{stage}/attachments/`，返回数组，字段含 `id` `stage` `folder_id` `file_url` `preview_pdf_url` `original_name` `is_image` `display_zone` `conversion_status` `review_status` `reject_reason` `uploaded_by_name` `created_at`
- 文件夹列表：`GET /api/orders/{id}/stages/{stage}/folders/`，字段 `id` `name` `parent_id`
- 附件上传：`POST .../attachments/`，multipart 字段 `file` `display_zone` `folder_id`
- 图片上传：`POST /api/orders/{id}/rich-media/`，multipart 字段 `file`，返回 `{ url }`，仅需登录
- 留言创建：`POST /api/orders/{id}/comments/`，body `{ content, stage }`，`content` 允许纯 `<img>`
- 推进 / 回档：`POST /api/orders/{id}/advance/`、`/rollback/`，无请求体，成功返回订单详情
- 通知：`GET /api/notifications/`（`page` `page_size`，返回 `data.items` + `data.pagination`）、`GET /api/notifications/unread-count/`、`POST /api/notifications/{pk}/read/`、`POST /api/notifications/read-all/`

错误码：`AUTH_FORBIDDEN`(403) `ORDER_ALREADY_DONE`(400) `ORDER_AT_FIRST_STAGE`(400) `VALIDATION_ERROR`(400)。

权限镜像 [backend/apps/common/permissions.py](backend/apps/common/permissions.py)：

```python
ROLE_STAGE_MAP = {"purchase": "purchase", "warehouse": "warehouse", "production": "production"}
# admin 可操作全部 4 个工作阶段；其他角色仅本阶段
# canRollback = 对「上一阶段」有推进权，且当前不在 order 阶段
```

## 两条上传路径的设计

后端拒绝「图片 + panel 区」（返回 `VALIDATION_ERROR: 图片请使用图片区富文本编辑`），因此分成两条链路：

```mermaid
flowchart TD
  pick[用户点上传]
  pick -->|拍照 相册| img[chooseImage]
  pick -->|微信会话文件| doc[chooseMessageFile]
  img --> rm["POST orders/id/rich-media 得到 url"]
  rm --> cmt["POST orders/id/comments content 为 img 标签"]
  cmt --> board[图片出现在留言板]
  doc --> att["POST attachments display_zone=panel"]
  att --> zone[文件出现在附件卡片]
```

附件卡片与 PC 文件区口径一致，只展示 `display_zone === 'panel' && !is_image`（参照 [frontend/src/components/StageFileTree.vue](frontend/src/components/StageFileTree.vue) 第 252 行）。

## 实现步骤

### 1. 基础设施（无 UI）

- [miniapp/src/api/http.js](miniapp/src/api/http.js) 新增 `uploadFile({ url, filePath, name = 'file', formData })`：包 `uni.uploadFile`，手动加 `Authorization: Bearer`，`JSON.parse(res.data)` 后按 `code === 'OK'` 解包，401 走现有 `clearAuth` + `reLaunch`，失败抛 `{ code, message }`（与 `request` 行为对齐）。
- 新建 [miniapp/src/utils/permissions.js](miniapp/src/utils/permissions.js)：`canUploadOrAdvance(role, stage)`、`canRollback(role, currentStage)`，逐行镜像后端逻辑。
- 新建 [miniapp/src/utils/fileKind.js](miniapp/src/utils/fileKind.js)：按扩展名判断 `openDocument` 支持类型（`doc docx xls xlsx ppt pptx pdf`），导出 `extOf(name)`、`canOpenDoc(name)`。
- [miniapp/src/api/index.js](miniapp/src/api/index.js) 新增：`stageAttachmentListApi` `stageFolderListApi` `stageAttachmentUploadApi` `orderRichMediaUploadApi` `orderStageAdvanceApi` `orderStageRollbackApi` `notificationListApi` `notificationUnreadCountApi` `notificationReadApi` `notificationReadAllApi`（沿用「资源+动作+Api」命名）。

### 2. i18n 文案

[miniapp/src/i18n/zh-CN.js](miniapp/src/i18n/zh-CN.js) 与 [miniapp/src/i18n/ko-KR.js](miniapp/src/i18n/ko-KR.js) 成对新增：

- `attachments.*`：title / empty / uploadFile / uploadImage / uploading / uploadSuccess / pendingReview / approved / rejected / rejectReason / previewUnsupported / converting / sizeExceeded / noPermission
- `notifications.*`：title / empty / markAllRead / allRead / unread / loadMore / noMore / eventComment / eventUpload / eventAdvance / eventRollback
- `orderDetail.*` 追加：advance / rollback / advanceConfirm / rollbackConfirm / advanceSuccess / rollbackSuccess / alreadyDone / atFirstStage

`event_type` 用本地映射转文案（后端 `event_type_label` 只有中文），映射表放通知页。

### 3. 详情页附件卡片（A）

改 [miniapp/src/pages/order-detail/index.vue](miniapp/src/pages/order-detail/index.vue)，插在 `.progress` 卡片之后、`.search-row` 之前，新增 `.attachments` 白底卡片：

- 阶段切换：4 个工作阶段 chip，默认选中 `order.current_stage`（`done` 时回落到 `production`）
- 进页后并发拉取 4 个阶段的附件与文件夹（`Promise.allSettled`），结果存 `attachmentMap` / `folderNameMap`，chip 上显示各阶段文件数
- 条目展示：`original_name`、文件夹名标签、`uploaded_by_name`、`created_at`、审核徽标（`pending` / `approved` / `rejected` + `reject_reason`）
- 预览分支：
  - `conversion_status === 'done'` 且有 `preview_pdf_url` → `uni.downloadFile` + `uni.openDocument({ fileType: 'pdf' })`
  - `canOpenDoc(original_name)` → 下载后 `openDocument`
  - `conversion_status` 为 `pending` / `processing` → 提示「预览生成中」
  - 其余 → 提示不支持预览
- 图片附件（`is_image`）不进此列表，避免与留言板重复

### 4. 上传（C）

同一文件内，附件卡片右上角两个按钮，仅当 `canUploadOrAdvance(user.role, selectedStage)` 为真时显示：

- 「上传文件」：`uni.chooseMessageFile({ count: 1, type: 'file' })` → 前端校验 ≤ 20MB（与 `GOTENBERG_CONVERT_MAX_BYTES` 一致）→ `stageAttachmentUploadApi(orderId, stage, filePath, { display_zone: 'panel' })` → 成功后刷新该阶段附件；若 stage 属 `purchase/warehouse/production`，提示「已提交，等待审核」
- 「上传图片」：`uni.chooseImage({ count: 1 })` → `orderRichMediaUploadApi` 拿 `url` → `orderCommentCreateApi(orderId, stage, '<img src="url" />')` → 成功后 `loadComments()`，图片经现有 `normalizeRichHtml` + `rich-text` 渲染
- 上传中禁用按钮并显示 `uni.showLoading`；`AUTH_FORBIDDEN` 提示无权限

### 5. 阶段推进 / 回档（D）

同一文件，按钮放 `.progress` 卡片底部：

- 「完成当前阶段」：`order.current_stage !== 'done'` 且 `canUploadOrAdvance(role, order.current_stage)` 时显示
- 「回档」：`canRollback(role, order.current_stage)` 时显示
- 均先 `uni.showModal` 二次确认；成功后用响应 `data` 直接覆盖 `order`（后端返回完整订单详情），并刷新当前阶段附件
- 错误码映射：`ORDER_ALREADY_DONE` → `orderDetail.alreadyDone`，`ORDER_AT_FIRST_STAGE` → `orderDetail.atFirstStage`，`AUTH_FORBIDDEN` → `attachments.noPermission`

### 6. 通知中心（B）

- 新建 [miniapp/src/pages/notifications/index.vue](miniapp/src/pages/notifications/index.vue)，在 [miniapp/src/pages.json](miniapp/src/pages.json) 注册（`enablePullDownRefresh: true`），不引入 `tabBar`，保持现有 `navigateTo` 导航结构
- 列表：`notificationListApi({ page, page_size: 20 })`，`onReachBottom` 加载下一页（用 `pagination.total_pages` 判断到底），`onPullDownRefresh` 重置到第 1 页
- 条目：事件文案 + `order_no` + `stage` 标签 + `summary` + `actor_name` + `created_at`；`is_read === false` 显示未读点
- 交互：点条目 → `notificationReadApi(id)` → `navigateTo` 订单详情；顶部「全部已读」→ `notificationReadAllApi` → 重载
- 入口：[miniapp/src/pages/orders/index.vue](miniapp/src/pages/orders/index.vue) 头部行加铃铛按钮，`onShow` 调 `notificationUnreadCountApi` 显示未读数（沿用现有 `unreadLabel` 的 99+ 规则）

### 7. 构建与联调自检

- `npm run dev:mp-weixin` 保证增量编译无报错，再 `npm run build:mp-weixin`
- 微信开发者工具真机/模拟器验证四条主链路
- 用 admin 与非 admin（如 purchase）两个账号各走一遍，确认按钮显隐与 403 提示

## 风险与缓解

- **downloadFile 域名白名单**：附件预览走 `uni.downloadFile`，需在微信公众平台把 `https://www.rysenworks.com` 加到 **downloadFile 合法域名**。缓解：这是配置项，实现前先配好；开发期靠「不校验合法域名」。
- **Office 预览失败**：`openDocument` 只认白名单格式，且依赖 Gotenberg 转换结果。缓解：按 `conversion_status` 分三态提示，不支持时明确告知去 PC 查看。
- **大文件上传超时**：小程序上传无进度回调可靠性差。缓解：前端限制 20MB，`uni.showLoading` 期间禁用按钮，失败给可重试提示。
- **通知列表无用户范围隔离**：后端 `NotificationListView` 返回全量通知（与 PC 现状一致）。缓解：本版保持一致不改后端，作为已知问题记录，不在此次范围。
- **误触推进/回档影响流程**：缓解：`showModal` 二次确认 + 按钮按角色显隐 + 成功后立即刷新订单。
- **图片留言与 PC 富文本兼容**：缓解：只发 `<img src>` 单标签，`sanitize_html` 与 `html_has_content` 均已放行 `<img>`，PC 端 `rich-text` 展示无需改动。

## 验收标准

1. 详情页附件卡片可切换 4 个阶段，chip 显示各阶段文件数，空阶段显示空态文案（非硬编码中文）。
2. 点击 Office 附件能唤起系统预览；转换未完成时提示「预览生成中」；不支持格式提示不支持，均不白屏不报错。
3. 附件条目正确显示待审核 / 已同意 / 已拒绝徽标，被拒绝时可见拒绝理由。
4. purchase 角色在 `purchase` 阶段可见上传按钮，在 `warehouse` 阶段不可见；admin 在 4 个阶段均可见。
5. 上传 20MB 以上文件被前端拦截并提示；正常文件上传后出现在列表，且在审核阶段提示等待审核。
6. 上传图片后，图片以留言形式出现在留言板并正常渲染；PC 端刷新同一订单能看到同一条图片留言。
7. 推进成功后进度条前进一格且订单信息刷新；已完成订单点推进返回 `ORDER_ALREADY_DONE` 对应文案；无权角色看不到按钮。
8. 回档按钮仅对上一阶段有权者显示；在 `order` 阶段不显示。
9. 通知页首屏 20 条，上拉加载下一页，到底提示无更多；下拉刷新回到第 1 页。
10. 点通知条目跳到对应订单详情，返回后该条不再显示未读点；「全部已读」后未读数归零。
11. 订单列表铃铛未读数与 `unread-count` 一致，超过 99 显示 `99+`。
12. 切换韩语后，以上所有新增文案均无中文残留、无 key 名裸露。
13. `npm run build:mp-weixin` 构建成功，无新增 lint / 编译错误。
14. `git diff` 不包含 `backend/` 与 `frontend/` 下任何改动。

## 需要你做的配置

微信公众平台 → 开发管理 → 开发设置 → 服务器域名，**downloadFile 合法域名**填 `https://www.rysenworks.com`（`request` 已配好）。这一项不配，附件预览在正式版会失败。

## 下一步

确认方案后进入 `feature-implementation`，按上述 7 步顺序编码，收尾用 `review-harness` 与 `self-check-after-change`。