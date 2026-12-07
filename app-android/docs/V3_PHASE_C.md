# 安卓 V3 · 阶段 C（高频业务换皮）

依据：`RYSENWorks_Android_APP_重新设计_Plan_20261118.html` 第 06/07/08/09 节。  
承接 [V3_PHASE_A.md](./V3_PHASE_A.md) / [V3_PHASE_B.md](./V3_PHASE_B.md)。

## 范围

**已做**

| 模块 | 要点 |
|---|---|
| 来料 Tab | `AppPage` + 分段 + 搜索/筛选；`ArrivalLine` 物料名优先、数量对、`原→新`；`ImportPreview` 全屏换皮 |
| 库存列表 | `BusinessRow` + 新建入口；tokens |
| 库存详情 | 默认「流水」；出入库在概览；编辑/删除次级；`AppButton`/`Field` |
| 库存表单 | `AppPage` + `Field` + 底栏保存 |
| 审批列表 | 范围分段 + 搜索/筛选 + 新申请底栏 |
| 审批表单/详情 | `AppPage` + 主次/危险按钮语义 |

**未做（已移交阶段 D / E）**

- 排产、BOM、消息、我的+工作台、订单表单 → 见 [V3_PHASE_D.md](./V3_PHASE_D.md)
- Tab / 仪表盘 / 后端 API / `miniapp/` / 真机 dp → 阶段 E 或外延

## 功能可发现自检

- [ ] 来料「导入」具名；调交货数 ± 仍可用；pendingOpen 深链仍生效
- [ ] 库存：新建、流水、入库/出库具名可达；删流水需确认
- [ ] 审批：新申请底栏；通过 `primary` / 驳回 `danger`；翻译仍为可见文字入口
- [ ] 客户/无权限角色不误显写入口
- [ ] 未改五 Tab、未改订单 IA、未动后端与 `miniapp/`
