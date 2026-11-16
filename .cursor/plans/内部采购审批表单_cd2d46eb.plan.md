---
name: 内部采购审批表单
overview: 在行政审批中新增「内部采购」表单类型：全体内部员工可提交；采购与管理员可查看待办并审批；复用现有明细行与通过/驳回/撤回流程。
todos:
  - id: be-form-type
    content: 模型/序列化/服务增加 supply_purchase 与 content 校验
    status: completed
  - id: be-perm-scope
    content: 采购可见性、todo/all、决策权限与 todo_count + 单测
    status: completed
  - id: fe-form-ui
    content: SupplyPurchaseForm + 表单/详情/列表/打印/i18n
    status: completed
  - id: fe-badge
    content: 采购显示待办 tab 与导航徽标
    status: completed
isProject: false
---

# 内部采购（行政审批表单）

## 目标与范围

**做**
1. 在现有行政审批中新增表单类型 `supply_purchase`（内部采购申请），用于公司内用品（纸巾、办公用具等）。
2. **提交**：全体内部员工（非客户），与现有审批一致。
3. **处理**：采购角色 + 管理员可对「内部采购」待办做通过/驳回；其它表单类型审批权仍仅管理员。
4. 采购可看「待审批 / 全部」，但**仅限 `supply_purchase`**；管理员仍看全部类型。

**不做**
- 不新建独立菜单/app；不入库库存联动；不接供应商/预算；不做多级审批或「处理中/已采购」额外状态（本轮仍用 pending/approved/rejected/withdrawn）。
- 不改小程序审批（本轮仅 Web）。
- 不要求附件（费用单仍强制收据；本类型附件可选）。

## 固定策略

| 项 | 策略 |
|----|------|
| 表单码 | `supply_purchase`；单号前缀 `NG`；默认标题「内部采购申请」 |
| content | `need_by_date`（希望到货日，必填）、`category`（`office`/`cleaning`/`consumable`/`other`）、`reason`（事由）、`items`（复用 [`LineItemSerializer`](backend/apps/approvals/serializers.py)：名称/数量/单价≥0/备注，≥1 行，≤50）、`amount` 自动汇总 |
| 决策权限 | 新函数 `canDecideApproval(user, approval)`：`supply_purchase` → `admin` 或 `purchase`；其它类型 → 仅 `admin` |
| 可见性 | 详情 `_visible`：admin 全量；purchase 可见「本人全部」+「任意人的 supply_purchase」；其它角色仅本人 |
| 列表 scope | `todo`/`all`：admin 不变；purchase 允许，且强制 `form_type=supply_purchase`（若请求带其它 form_type → 403 或空结果，定：**403 AUTH_FORBIDDEN**） |
| 徽标 | [`ApprovalTodoCountView`](backend/apps/approvals/views.py)：admin 仍计全部 pending；purchase 只计 pending 的 `supply_purchase`；前端 [`AppLayout`](frontend/src/views/AppLayout.vue) / [`ApprovalListView`](frontend/src/views/ApprovalListView.vue) 对 `auth.role==='purchase'` 也显示 todo/all 与徽标 |
| 迁移 | 更新 `FormType` choices（AlterField），无数据回填 |

```mermaid
flowchart LR
  Staff["内部员工提交"] --> Pending["pending"]
  Pending --> Buyer["采购或管理员通过或驳回"]
  Buyer --> Done["approved / rejected"]
  Pending --> Withdraw["申请人撤回"]
```

## 实现步骤

1. **模型/服务**：[`models.py`](backend/apps/approvals/models.py) 增加 `SUPPLY_PURCHASE`；[`services.py`](backend/apps/approvals/services.py) 补 `DOC_PREFIX`/`TITLE`/`translatableFields`；金额写入同 expense/proposal。
2. **序列化**：[`ApprovalWriteSerializer`](backend/apps/approvals/serializers.py) 增加 `_supplyPurchaseContent`。
3. **权限与列表**：改 [`views.py`](backend/apps/approvals/views.py) 的 `_visible`、collection GET scope、`ApprovalDecisionView`（去掉纯 `IsAdminRole`，改为 `IsNotCustomerRole` + `canDecideApproval`）、todo_count。
4. **单测**：创建/校验；purchase 可审批 supply、不可审批 leave；warehouse 不可审批；purchase todo 只含 supply；purchase 看他人 leave 详情 404。
5. **前端**：新增 [`SupplyPurchaseForm.vue`](frontend/src/components/approvals/SupplyPurchaseForm.vue)；接入 [`ApprovalFormView`](frontend/src/views/ApprovalFormView.vue)、[`ApprovalDetailView`](frontend/src/views/ApprovalDetailView.vue)（`canDecide`）、[`ApprovalListView`](frontend/src/views/ApprovalListView.vue) tabs、[`ApprovalPrintSheet`](frontend/src/components/approvals/ApprovalPrintSheet.vue)；i18n zh/ko（types、categories、字段）。
6. **徽标**：`useApprovalTodo` 保持；AppLayout 徽标条件改为 `isAdmin || role===purchase`。

## 风险与缓解

- **命中面 D（权限）**：采购不得扩大到其它审批类型；scope/详情/决策三处同一规则；单测锁死。
- **命中面 A（列表）**：无新重查询；purchase 的 todo/all 已按 form_type 过滤，行量与现审批同级，无需额外分页改造。
- **命中面 E（前端）**：复用 `ApprovalLineItems`，避免重复明细组件。
- **未命中**：B/C/F。

## 验收标准

1. 任意内部角色可提交「内部采购」；客户不可见审批入口（沿用现逻辑）。
2. 采购在「待审批」看到所有人的内部采购 pending，可通过/驳回；驳回必填意见。
3. 采购不能审批休假等其它类型（API 403）；不能打开他人非内部采购详情（404）。
4. 管理员行为与现网一致，且也可处理内部采购。
5. 明细至少 1 行；单价可为 0；附件可选；单号形如 `NG-YYYYMMDD-001`。
6. 采购侧导航徽标显示内部采购待办数。

## 建议的下一步

确认后进入 `feature-implementation`。
