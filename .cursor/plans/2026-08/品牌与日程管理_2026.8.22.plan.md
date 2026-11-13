---
name: 品牌与日程管理
overview: 将产品名改为 RysenWorks；新增「日程管理」日历页（日/周/月），用订单起始日→交货日绘制跨日色条。起始日沿用现有后端：创建当天自动生成。
todos:
  - id: rename-rysenworks
    content: i18n + index.html 品牌改为 RysenWorks
    status: completed
  - id: api-schedule
    content: 订单 schedule 区间接口 + 交货日校验
    status: completed
  - id: ui-schedule
    content: FullCalendar 日程页 + 路由/导航/i18n/API
    status: completed
  - id: deploy-check
    content: build + Compose 前端（及后端）验收
    status: completed
isProject: false
---

# RysenWorks 改名 + 日程管理

## 目标与范围

**做：**
1. 界面品牌名统一为 **RysenWorks**（顶栏、登录页、浏览器标题、中韩 i18n）。
2. 新增一级菜单 **日程管理**：日历支持 **日 / 周 / 月**；订单以 **起始日 → 交货日** 的跨日色条展示；点击色条进入对应订单详情。

**不做：**
- 不改设计方案文档 / PPT / README 文案（仅产品界面与 `index.html`）。
- 不做独立「手动新建日程」实体；日程数据源仅为订单。
- 不改订单阶段业务、不引入 PWA。

**已锁定口径（与现有代码一致）：**
- 新建订单必填 **交货日期** `delivery_date`（表单已有）。
- **起始日期** `start_date`：创建时后端自动设为当天（[`OrderCreateSerializer`](backend/apps/orders/serializers.py) 已 `start_date=timezone.localdate()`），只读，不回写。
- 日历区间：`start_date`（缺省时回退 `created_at` 日期）～ `delivery_date`（含首尾）。

```mermaid
flowchart LR
  createOrder[新建订单填交货日] --> autoStart[后端写 start_date=当天]
  autoStart --> calendarApi[日程区间查询]
  calendarApi --> bars[日周月跨日色条]
  bars --> orderDetail[点击进订单详情]
```

## 现状可复用点

| 能力 | 现状 |
|------|------|
| 字段 | [`Order`](backend/apps/orders/models.py) 已有 `delivery_date`、`start_date` |
| 自动起始日 | 创建序列化器已写入 |
| 详情展示 | [`OrderDetailPanel.vue`](frontend/src/components/OrderDetailPanel.vue) 已显示两日期 |
| 品牌文案 | [`zh-CN.js`](frontend/src/i18n/zh-CN.js) / [`ko-KR.js`](frontend/src/i18n/ko-KR.js) 的 `appName`；[`index.html`](frontend/index.html) title |

缺口：无日程页；无按日期区间拉取订单的专用接口；前端无日历组件依赖。

## 实现步骤

### 1. 品牌改名（前端）

- `appName`：`zh-CN` / `ko-KR` 均改为 `RysenWorks`（品牌名不翻译）。
- [`frontend/index.html`](frontend/index.html) `<title>` → `RysenWorks`。
- 顶栏/登录已用 `t('appName')`，无需再改组件逻辑。

### 2. 后端：日程区间接口 + 校验加固

遵循 `backend-feature-guide`；**无需新模型/迁移**（字段已存在）。

在 [`OrderViewSet`](backend/apps/orders/views.py) 增加 list action，例如：

- `GET /api/orders/schedule/?from=YYYY-MM-DD&to=YYYY-MM-DD`
- 重叠条件：`start_date <= to` 且 `delivery_date >= from`（`start_date` 为空时用 `created_at__date`）。
- 权限：`IsAuthenticated`（与订单列表一致）。
- 响应：精简字段即可（`id`、`order_no`、`name`、`start_date`、`delivery_date`、`current_stage`），统一 `ok(...)` 包。

在 [`OrderCreateSerializer` / `OrderWriteSerializer`](backend/apps/orders/serializers.py) 增加校验：`delivery_date >=` 创建当天（或 `>= start_date`），避免负向区间色条。

### 3. 前端：日历页

- 依赖：安装 `@fullcalendar/vue3` + `@fullcalendar/core` + `@fullcalendar/daygrid` + `@fullcalendar/timegrid` + `@fullcalendar/interaction`（月用 dayGrid；周/日用 timeGrid，事件一律 `allDay`，跨日条由 FullCalendar 绘制）。
- 新建 [`frontend/src/views/ScheduleView.vue`](frontend/src/views/ScheduleView.vue)：
  - 视图切换：月 / 周 / 日（FullCalendar 内置 headerToolbar）。
  - `datesSet` 时按可视范围调用 `orderScheduleApi({ from, to })`。
  - 事件映射：`title = order_no + name`；`start = start_date`；`end = delivery_date + 1 天`（FullCalendar 全天 end 为排他）；`backgroundColor` 按 `current_stage` 固定色板。
  - `eventClick` → `router.push({ name: 'orders', query: { order: id } })`。
- [`frontend/src/api/index.js`](frontend/src/api/index.js)：`orderScheduleApi`。
- 路由 [`router/index.js`](frontend/src/router/index.js)：`/schedule` → `ScheduleView`。
- [`AppLayout.vue`](frontend/src/views/AppLayout.vue)：桌面导航 + 抽屉增加「日程管理」链接（建议放在订单后）。
- i18n：`nav.schedule`、`schedule.title`（中/韩）。

### 4. 订单创建侧轻量提示（可选但建议）

- 创建弹窗交货日旁增加只读提示：起始日将自动设为今天（i18n key）；不新增可编辑起始日控件。
- 列表是否加「起始日」列：本方案**不加**，详情已展示即可。

### 5. 构建与部署验收

- `npm run build` + Compose 更新 frontend（及若改后端则 rebuild backend）。
- 浏览器抽查：品牌文案、三视图色条、点击进订单、桌面布局不被破坏。

## 风险与缓解

| 风险 | 缓解 |
|------|------|
| FullCalendar 全天 `end` 排他导致交货日少画一天 | 事件 `end` 传 `delivery_date + 1 day` |
| 历史订单 `start_date` 为空 | 查询与映射回退 `created_at` 日期 |
| 交货日早于创建日 | 写接口校验拒绝并返回可读 `message` |
| 色条过多拥挤 | 标题用短 `order_no`；点击进详情看全名 |

## 验收标准

1. 登录页、顶栏、浏览器标题均为 **RysenWorks**（切换韩文后品牌名仍为 RysenWorks）。
2. 顶栏/抽屉可见「日程管理」，进入后可切换日、周、月。
3. 新建订单必填交货日；创建成功后 `start_date` 为当天；详情可见两日期。
4. 日程上该订单以跨日色条覆盖起始日～交货日；改视图后色条仍正确。
5. 点击色条跳到订单分栏详情（`?order=`）。
6. 未登录不可访问日程接口；桌面端其它菜单行为不变。

## 建议的下一步

确认本方案后进入 `feature-implementation` 按上表编码；若你希望「起始日 ≠ 创建当天」（例如交货日前推 N 天），请在确认前说明，否则按现有自动规则实现。
