---
name: ERP 从零实现计划
overview: 依据已定稿的《公司内部 ERP 网站系统设计方案》，在空仓库中从零搭建 Vue3 + DRF + PostgreSQL + Redis + Caddy + Compose，按依赖顺序交付登录壳、订单阶段工作台、库存出入库与通知，明确不做 Dashboard/统计。
todos:
  - id: phase0-scaffold
    content: Phase 0：backend/frontend 脚手架 + Compose/Caddy/.env
    status: completed
  - id: phase1-auth-catalog
    content: Phase 1：JWT 登录、三角色、客户/产品主数据、前端壳与路由守卫
    status: completed
  - id: phase2-orders-stage
    content: Phase 2：订单 + 四阶段工作台（文件/留言/审核/推进）
    status: completed
  - id: phase3-inventory
    content: Phase 3：库存增减 + 出入库记录（含理由）
    status: completed
  - id: phase4-notifications
    content: Phase 4：留言/上传写通知 + 顶栏列表跳转与已读
    status: completed
  - id: phase5-verify
    content: Phase 5：Compose 自检 + 对照方案验收 + 审查
    status: completed
isProject: false
---

# ERP 系统从零实现计划

## 目标与范围

**目标：** 按 [`公司内部 ERP 网站系统设计方案.md`](公司内部%20ERP%20网站系统设计方案.md) 落地可运行的第一版内部 ERP。

**仓库现状：** 目前仅有方案文档与 `.cursor` 技能，无 `frontend`/`backend` 代码；需整仓脚手架。

**做（MVP）：**
- 登录 + 三角色：普通员工 / 仓库人员 / 管理员
- 订单管理：列表、新建（客户/产品/数量/交货日/备注）、状态条、四阶段工作台（文件+留言+完成本阶段）
- 采购/仓库/生产附件审核（同意 / 不同意必填理由）；订单阶段上传免审
- 库存管理：增减库存、必填理由、出入库记录
- 全局通知：四阶段留言/上传产生通知，可跳转对应订单阶段
- Docker Compose 一键起：frontend、backend、db、redis、caddy

**不做：**
- Dashboard、数据统计/报表
- 采购明细、BOM/工艺、订单内库存记账
- 多租户、复杂订阅过滤、MinIO/对象存储（第一版用本地 media 卷）
- 站外推送（邮件/企微等）

**已定技术默认值：**
- 后端 Django 5 + DRF；认证 SimpleJWT；响应包符合 `01-foundation-api-contract`
- 前端 Vue 3 + Vue Router + Pinia + Element Plus + vue-i18n（zh-CN）
- DB PostgreSQL；缓存 Redis（Session/缓存即可）；文件存 Django `MEDIA_ROOT` + Compose volume
- 单公司内部系统，不做 `tenant_id` 隔离；重点做认证、角色权限与资源归属

## 目标信息架构

```mermaid
flowchart TB
  login[Login]
  shell[AppShell]
  orders[OrderList_Create]
  stage[StageWorkbench]
  inv[Inventory]
  notif[Notifications]

  login --> shell
  shell --> orders
  shell --> inv
  shell --> notif
  orders --> stage
  stage -->|"comment_or_upload"| notif
  notif -->|"click"| stage
```

## 实现步骤（依赖顺序）

### Phase 0 — 脚手架与 Compose

- 新建目录：`backend/`、`frontend/`、根目录 `docker-compose.yml`、`Caddyfile`、`.env.example`
- 后端：Django 项目 + apps 骨架：`accounts`、`catalog`（客户/产品）、`orders`、`inventory`、`notifications`、`common`（统一响应/异常）
- 前端：Vite + Vue3 工程；路由仅：登录、订单、订单详情/阶段、库存、通知；顶栏入口无 Dashboard
- Compose 服务对齐方案第十六章；媒体与静态文件路由在 Caddy/后端挂载中打通

### Phase 1 — 账号、角色与主数据

- 用户模型扩展 `role`：`staff` / `warehouse` / `admin`
- 登录/刷新 Token；前端请求封装 + 鉴权路由守卫
- 客户、产品简易 CRUD（管理员可维护；创建订单用下拉）；可附 seed 命令造演示数据
- 权限：库存增减限仓库人员+管理员；附件审核限管理员

### Phase 2 — 订单与阶段工作台（核心）

- 模型：`Order`（编号自动生成、当前阶段、创建人等）；`StageAttachment`；`StageComment`；审核字段（状态、拒绝理由、审核人/时间）
- API（资源化示例）：
  - `GET/POST /api/orders/`
  - `GET /api/orders/{id}/`
  - `POST /api/orders/{id}/advance/`（完成本阶段）
  - `GET/POST /api/orders/{id}/stages/{stage}/attachments/`
  - `POST /api/orders/{id}/stages/{stage}/attachments/{id}/review/`（同意/拒绝）
  - `GET/POST /api/orders/{id}/stages/{stage}/comments/`
- 前端：订单列表/新建；详情顶状态条；四阶段共用工作台组件（上文件下留言）；图片缩略图+预览；采购/仓库/生产展示审核态与管理员审核操作
- 遵循 `backend-feature-guide`：Serializer 校验、权限类、统一 `code/message/data`

### Phase 3 — 库存管理

- 模型：`StockItem`（按产品）、`StockMovement`（入库/出库、数量、理由、操作人、时间、结余）
- API：库存列表、增减（事务内改结余+写流水）、出入库记录列表（分页筛选）
- 前端：选产品 → 增减+必填理由 → 记录列表；无统计图

### Phase 4 — 通知

- 模型：`Notification`（订单、阶段、类型 comment/upload、摘要、操作人、时间）；`NotificationRead`（用户已读）
- 在留言创建、附件上传成功后**同步写通知**（同请求事务内）
- API：通知列表（新在上）、未读数、标记已读
- 前端：顶栏通知入口；点击跳转 `订单详情?stage=...`

### Phase 5 — 收尾与验证

- 按 `self-check-after-change` + `docker-deploy`：compose up、迁移、健康检查、前端 build
- 按 `review-harness` 对照方案做提交前审查
- 回填方案第十七章「开发阶段规划」占位为实际里程碑（可选，确认实现后再改文档）

## 核心数据关系（简图）

```mermaid
erDiagram
  User ||--o{ Order : creates
  Order ||--o{ StageAttachment : has
  Order ||--o{ StageComment : has
  Order ||--o{ Notification : triggers
  Product ||--o{ StockItem : stocks
  StockItem ||--o{ StockMovement : movements
  StageAttachment ||--o| Notification : may_link
  StageComment ||--o| Notification : may_link
```

## 风险与缓解

| 风险 | 缓解 |
|------|------|
| 空仓范围易膨胀 | 严格按方案「非目标」；阶段工作台不写出入库记账 |
| 附件与审核状态不一致 | 上传与审核状态机写清；拒绝必填理由在 Serializer 强制 |
| 库存并发超卖/负数 | 增减用 DB 事务 + `select_for_update`；出库校验库存充足 |
| 通知刷屏 | 仅留言/上传写通知；库存变动不写；已读按用户隔离 |
| Compose 媒体 404 | 开发期 backend 直接服务 media；Caddy 显式反代 `/media/` |

## 验收标准

1. 登录后仅见订单管理、库存管理、通知；无 Dashboard/统计页
2. 可建订单并沿 订单→采购→仓库→生产→完成 推进；状态条正确
3. 各阶段可留言、上传；列表上方文件（图片可预览）、下方留言带时间戳
4. 采购/仓库/生产上传为待审核；管理员同意或拒绝（拒绝必填理由并展示）
5. 仓库人员可增减库存；无理由不可提交；每次有出入库记录含理由与结余
6. 四阶段留言/上传出现在通知；点击进入对应订单阶段；库存增减不出现在通知
7. `docker compose up -d` 后可浏览器访问完整主路径

## 建议的下一步

确认本计划后，进入 `feature-implementation`，**从 Phase 0 + Phase 1 开始编码**（脚手架、登录、角色、客户/产品、空壳导航），再按 Phase 2→5 推进。
