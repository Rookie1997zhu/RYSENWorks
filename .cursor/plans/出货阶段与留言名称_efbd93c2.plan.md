---
name: 出货阶段与留言名称
overview: 在生产与完成之间新增“出货”阶段，由仓库角色负责且附件需要管理员审核；同步 Web 与小程序的流程、权限和文案，并把留言人从账户号改为用户名称。
todos:
  - id: backend-stage-flow
    content: 新增 shipping 阶段、choices 迁移与后端推进/回档流程
    status: completed
  - id: backend-permissions-review
    content: 仓库多阶段权限、出货审核与通知阶段映射
    status: completed
  - id: comment-display-name
    content: 留言 author_name 改为姓名优先、账户号回退
    status: completed
  - id: web-shipping-stage
    content: 同步 Web 步骤条、权限、完成默认阶段、日程颜色和 i18n
    status: completed
  - id: miniapp-shipping-stage
    content: 同步小程序阶段流程、权限、附件区和中韩文案
    status: completed
  - id: verify-stage-regression
    content: 执行迁移检查、接口权限回归及 Web/小程序构建验证
    status: completed
isProject: false
---

# 出货阶段与留言名称

## 目标与范围

- 订单阶段调整为：`订单 → 采购 → 仓库 → 生产 → 出货 → 完成`。
- “出货”由仓库角色负责：仓库用户可操作“仓库”和“出货”两个阶段；管理员仍可操作全部阶段。
- 出货阶段附件需要管理员审核，与采购、仓库、生产一致。
- Web 和小程序同步新增出货节点、附件区、权限、通知跳转与中韩文案，避免后端新增后客户端流程错位。
- 留言区 `author_name` 改为优先显示用户姓名 `first_name`，为空时兼容回退到账户号 `username`。
- 不新增“出货”角色，不改现有账号数据，不改附件上传人/审核人显示规则，不自动部署。

## 实现步骤

### 1. 后端阶段模型与兼容迁移

- 修改 [backend/apps/orders/models.py](backend/apps/orders/models.py)：在 `Order.Stage` 增加 `SHIPPING = "shipping", "出货"`，并在 `STAGE_FLOW` 的 `production` 与 `done` 之间插入 `shipping`。
- 生成 orders 下一序号迁移，更新 `Order.current_stage`、`StageAttachment.stage`、`StageFolder.stage`、`StageComment.stage` 的 choices 元数据；迁移不回填业务数据、不触发外部操作。
- 现有 `done` 订单保持完成；现有 `production` 订单下一次推进进入 `shipping`，无需数据改写。

### 2. 后端权限、审核与通知链路

- 修改 [backend/apps/common/permissions.py](backend/apps/common/permissions.py)：增加 `STAGE_SHIPPING`，将角色到阶段的单值映射改为可支持多阶段的集合映射，使仓库角色可操作 `warehouse` 和 `shipping`；同步 `ALL_WORK_STAGES` 与回档流程。
- 修改 [backend/apps/orders/views.py](backend/apps/orders/views.py)：
  - `VALID_STAGES` 加入 `shipping`，允许留言、附件和文件夹操作；
  - `REVIEW_REQUIRED_STAGES` 加入 `shipping`；
  - 推进通知的阶段名称映射补充“出货”。
- 保持现有语义：生产角色把订单从生产推进到出货；仓库角色在出货阶段上传/整理文件并推进到完成；完成订单回档到出货时由仓库角色具备操作权限；管理员始终可操作和回档。

### 3. 留言人显示用户名称

- 修改 [backend/apps/orders/serializers.py](backend/apps/orders/serializers.py)：把 `StageCommentSerializer.author_name` 从直接读取 `author.username` 改为 `SerializerMethodField`，复用现有 `user_display_name()`。
- 返回字段名和 API 结构保持不变，因此 Web [frontend/src/components/StageWorkbench.vue](frontend/src/components/StageWorkbench.vue) 与小程序 [miniapp/src/pages/order-detail/index.vue](miniapp/src/pages/order-detail/index.vue) 无需改展示代码；历史留言也会立即按当前用户名称显示。

### 4. Web 订单详情与权限同步

- 修改 [frontend/src/stores/auth.js](frontend/src/stores/auth.js)：将角色阶段权限改为多阶段映射，仓库角色包含 `warehouse/shipping`；推进和回档顺序加入 `shipping`。
- 修改 [frontend/src/components/OrderDetailPanel.vue](frontend/src/components/OrderDetailPanel.vue)：步骤条增加“出货”，审核阶段包含 `shipping`，完成订单默认查看的最后工作阶段由 `production` 改为 `shipping`。
- 修改 [frontend/src/views/OrderListView.vue](frontend/src/views/OrderListView.vue)：完成订单打开详情时默认定位到 `shipping`。
- 修改 [frontend/src/views/ScheduleView.vue](frontend/src/views/ScheduleView.vue)：为 `shipping` 增加独立阶段颜色，避免回退到订单阶段颜色。
- 修改 [frontend/src/i18n/zh-CN.js](frontend/src/i18n/zh-CN.js) 与 [frontend/src/i18n/ko-KR.js](frontend/src/i18n/ko-KR.js)：增加 `order.stages.shipping` 的中韩文案。

### 5. 小程序阶段与权限同步

- 修改 [miniapp/src/utils/permissions.js](miniapp/src/utils/permissions.js)：工作阶段、审核阶段、管理员阶段集合、仓库角色多阶段权限、回档顺序和完成订单默认附件阶段全部加入 `shipping`。
- 修改 [miniapp/src/utils/richHtml.js](miniapp/src/utils/richHtml.js)：进度节点在 `production` 与 `done` 之间加入 `shipping`。
- 修改 [miniapp/src/pages/order-detail/index.vue](miniapp/src/pages/order-detail/index.vue)：详情步骤和附件阶段加入 `shipping`，确保可加载出货附件、留言和审核状态。
- 修改 [miniapp/src/i18n/zh-CN.js](miniapp/src/i18n/zh-CN.js) 与 [miniapp/src/i18n/ko-KR.js](miniapp/src/i18n/ko-KR.js)：增加出货阶段文案。

### 6. 自检与回归

- 后端执行迁移一致性检查、`manage.py check` 和阶段推进/回档接口冒烟；验证仓库、生产、管理员和无权限角色边界。
- Web 执行生产构建；小程序执行项目现有构建或静态检查命令。
- 验证新旧订单：已有完成订单不变；生产订单推进到出货；出货再推进到完成；完成回档到出货。
- 验证留言：有姓名显示姓名，无姓名回退账户号；Web 与小程序一致。

## 风险与缓解

- **多端阶段数组遗漏导致步骤错位**：后端、Web、小程序按同一顺序逐项更新，并覆盖 production/shipping/done 三个边界状态测试。
- **仓库角色原本只能对应一个阶段**：统一改为角色对应阶段集合，不在视图里堆叠特殊判断，避免前后端权限分叉。
- **现有完成订单兼容**：不改历史 `current_stage`；仅改变生产阶段后续推进目标。
- **审核流程遗漏**：后端和小程序的审核阶段集合同时加入 shipping，Web 审核提示与后端状态保持一致。
- **姓名为空**：沿用现有 helper，自动回退 username，API 字段不破坏兼容性。

## 验收标准

1. Web 与小程序的订单详情均显示六个节点：订单、采购、仓库、生产、出货、完成，顺序正确。
2. 生产角色可在生产阶段上传并推进至出货，但不能操作出货阶段。
3. 仓库角色可操作仓库和出货阶段，并可把出货推进至完成；采购及生产角色不能操作出货。
4. 管理员可操作所有工作阶段，并可审核出货附件。
5. 出货阶段上传的附件初始为待审核，未通过审核时遵循现有推进限制。
6. 完成订单打开详情默认定位到出货附件区；从完成回档后进入出货。
7. 现有已完成订单仍为完成，现有生产订单下一次推进进入出货。
8. 留言人有 `first_name` 时显示姓名；姓名为空时显示账户号；历史与新留言均生效。
9. Web、小程序的阶段文案、通知跳转、日程颜色和附件列表无 raw key、缺失节点或权限错位。
10. 后端检查、迁移检查、Web 构建和小程序检查均无阻塞错误。

```mermaid
flowchart LR
  OrderStage["订单"] --> PurchaseStage["采购"]
  PurchaseStage --> WarehouseStage["仓库"]
  WarehouseStage --> ProductionStage["生产"]
  ProductionStage --> ShippingStage["出货"]
  ShippingStage --> DoneStage["完成"]
  WarehouseRole["仓库角色"] --> WarehouseStage
  WarehouseRole --> ShippingStage
```
