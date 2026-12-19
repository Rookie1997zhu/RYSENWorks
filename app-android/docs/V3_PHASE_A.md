# 安卓 V3 · 阶段 A（视觉底座 + 组件样板）

依据：`RYSENWorks_Android_APP_重新设计_Plan_20261118.html` 第 03/07/09 节。  
本阶段只统一视觉语言与共享组件；订单深度信息架构留给阶段 B。

## Tokens（`src/styles/tokens.scss`）

| 语义 | 变量 | 值 |
|---|---|---|
| 品牌 | `$rw-brand` | `#1A3A4A` |
| 主操作 | `$rw-accent` | `#126B62` |
| 页面背景 | `$rw-bg` | `#F4F7F8` |
| 表面 | `$rw-paper` | `#FFFFFF` |
| 次操作底 | `$rw-secondary-bg` | `#EAF1F3` |
| 正文 | `$rw-text` | `#20343D` |
| 辅助 | `$rw-muted` | `#5F717A` |
| 分隔 | `$rw-line` | `#E2E9EC` |
| 错误/注意浅底 | `$rw-danger-bg` / `$rw-warn-bg` | `#F8ECE8` / `#F8F0E3` |

间距：`$rw-page-pad-x` / `$rw-space-*`；圆角：`$rw-radius-card` / `$rw-radius-control` / `$rw-radius-chip`；  
字级：`$rw-font-title` / `$rw-font-section` / `$rw-font-body` / `$rw-font-aux`（rpx 档，禁止全局粗暴放大）。

`uni.scss` 的 `$uni-color-primary`、文字/背景/边框已对齐上述 tokens。

## 共享组件（`src/components/app/`）

| 组件 | 说明 |
|---|---|
| `AppButton` | `primary` / `secondary`（浅底；`ghost` 别名） / `text` / `danger`；loading/disabled；触控 min-height |
| `Field` | 持久 label、必填 `*`、hint、error、尾部槽 |
| `SectionHeader` | 标题 + 可选副标题 + `action` 槽 |
| `BusinessEntry` | 图标/名/短说明入口行 |
| `BusinessRow` | 主标题 + 关键数字 + 次要元信息 |
| `AppPage` / `PageState` / `StatusChip` / `SearchField` / `FilterSheet` / `BottomActionBar` | 样式改吃 tokens；状态徽标不伪装成按钮 |

按钮选用：一区一主色实心（`primary`）；同区次动作用 `secondary`；弱入口用 `text`；破坏操作用 `danger`。

## 样板页范围

- `pages/orders/index.vue`：背景/卡片表面/创建入口/搜索/空态改用 tokens + 组件；筛选分页逻辑未改。
- `pages/order-detail/index.vue` + `OrderOverview` / `StageActions`：外壳与主次/危险按钮改用 `AppButton`；分区头/BOM 入口用 `SectionHeader` / `BusinessEntry`。

## 阶段 B 边界（本阶段未做）

- 订单详情概览四入口（BusinessEntry 宫格）与来料摘要重排
- 列表信息架构重构
- 五 Tab 增减、仪表盘 KPI
- 来料/库存/审批/BOM 全站换皮（阶段 C/D）
- 真机 dp 对照（阶段 E）

## 开发自检

- [ ] 长订单名：列表省略、详情可换行不炸布局
- [ ] 空列表：`PageState` 可读，背景为 `$rw-bg`
- [ ] 主 / 次 / 危险按钮并排：仅一个 `primary` 抢戏
- [ ] 中韩切换：辅助色 `#5F717A` 仍可读
- [ ] 未改 Tab、未加仪表盘、未动 `miniapp/`
