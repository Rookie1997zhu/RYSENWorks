# 安卓 V3 · 阶段 D（业务完整覆盖换皮）

依据：`RYSENWorks_Android_APP_重新设计_Plan_20261118.html` 第 06/08/09 节（设计「阶段 3 · 业务完整覆盖」）。  
承接 [V3_PHASE_A.md](./V3_PHASE_A.md) / [V3_PHASE_B.md](./V3_PHASE_B.md) / [V3_PHASE_C.md](./V3_PHASE_C.md)。

## 范围

**已做**

| 模块 | 要点 |
|---|---|
| 排产 | 工具区分段 + tokens；`WeekAgenda` / `MonthCalendar` / `DayOrderList` 去硬编码；图例按需；日清单订单名优先；无新仪表盘 |
| BOM 列表 | `AppPage` + 新建 `AppButton`；`BusinessRow` / `StatusChip`；删除确认保留 |
| BOM 详情 | `AppPage`；表头/明细弹层 `Field`；生成 `primary`；删行 `danger`；草稿↔确认与轮询不动 |
| 消息中心 | 筛选 chip；全部已读 `AppButton text`；行 tokens + `StatusChip` / `PageState`；深链与 badge 同步保留 |
| 我的 | 工作入口 `BusinessEntry`；账户/语言/推送分区；退出 `danger` |
| 工作台 | `SectionHeader` + 指标/待办/`BusinessEntry` 快捷/近 7 日排产；空态 `PageState`；客户隐藏不变 |
| 订单表单 | `AppPage` + `Field` + `BottomActionBar`；客户锁定、交期原因、封面规则保留 |
| CustomerPicker | tokens + `Field` / `AppButton` |
| 登录 | 品牌区 + `Field` + `AppButton primary block`；pending 通知先 orders 再消费顺序不变 |

**不做（阶段 E / 外延）**

- 真机 dp / 窄屏 / 韩文大字 / 安全区专项验收
- 五 Tab 增减、仪表盘 KPI、后端 API / 权限模型、`miniapp/`
- 重做订单列表/详情 IA（B）、来料/库存/审批（C）
- 排产算法、BOM 字段/生成协议、通知事件类型扩展
- 日报/质检 Panel 内部表单深改（阶段 B 已挂入口）

## 功能可发现自检

- [ ] 排产：周/月、今天、日清单进订单/请假可用；客户无请假块；无新仪表盘
- [ ] BOM：列表新建/删除、详情编辑明细/生成文档具名可达；`bom.view/create/edit/delete` 未放宽
- [ ] 消息：筛选 + 全读 + 进订单 + badge 正常
- [ ] 我的/工作台：入口与推送/语言/退出可用；客户隐藏规则正确
- [ ] 订单表单：创建/编辑权限、客户锁定、交期原因、封面规则保留
- [ ] 登录可进；深链仍为先 `orders` 再消费 pending
- [ ] 未改 Tab、未动后端与 `miniapp/`；A–C 范围未回滚重做

## 阶段 E 边界

阶段 D 通过后开启 **阶段 E（设备与使用验证）**：窄屏、韩文、安全区、返回栈与异步态；不以再换皮业务页为主。
