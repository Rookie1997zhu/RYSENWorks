# 会计管理 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在 ERP 里新增仅管理员可用的会计管理：订单台账与收款、月度销售与成本、费用、工资考勤、年度损益。

**Architecture:** 新建 Django app `apps.accounting`，引用订单但不改订单结构；金额全部由后端计算，前端只显示。前端一个 `AccountingLayout`（年份、页签、四张卡片）下挂各页面组件。

**Tech Stack:** Django 5、DRF、Vue 3、Element Plus、vue-i18n（zh-CN / ko-KR）。图表手写 SVG，不加依赖。

**Spec:** `docs/superpowers/specs/2026-12-14-accounting-design.md`（先读）。界面原型：`design-mockups/v2/project/Accounting*.dc.html`。

## Global Constraints

- 从 `feat/web-restyle` 开新分支 `feat/accounting`。未经用户同意不推送、不部署。
- 仅 `admin` 角色：所有接口 `permission_classes = [IsAuthenticated, IsAdminRole]`；路由 `meta: { admin: true }`。
- 全部人民币；金额 `DecimalField(max_digits=14, decimal_places=2)`，接口以两位小数字符串返回。
- 会计年度 1 月 1 日至 12 月 31 日；日期归属按本地时区 (`timezone.localdate`)。
- 所有金额的新增、修改、删除记审计，`target_type` 以 `accounting_` 开头。
- 蓝色 = 订单管理自动联动，橙色 = 手动录入。
- 所有用户可见文字同时写中文和韩文。
- 响应用 `apps.common.response.ok / fail`。函数名沿用仓库 camelCase。
- 后端测试命令（项目根目录）：
  `docker compose -f docker-compose.yml -f docker-compose.dev.yml run --rm --no-deps -T --entrypoint python backend manage.py test apps.accounting`
  下文写作 `TEST apps.accounting.<module>`。
- 前端没有测试框架：`npm run build`（`frontend/` 下）加浏览器检查。

## Review Focus

1. PI 存在但没有明细行 → 视为没有 PI（金额空），不能显示 0.00 并当作已收清。（Task 2）
2. 订单金额为空但已有收款 → 计入累计收款，不计入未收款和超额收款，不报错。（Task 2）
3. 收款金额为负或 0、出货数量为 0 → 拒绝；累计出货超过订单数量 → 允许，未出货显示负数。（Task 3）
4. 有收款的订单被删除 → 409 提示，不能变成 500。（Task 3）
5. 员工改类别后，以前月份的工资仍记在原类别下。（Task 5）

## File Structure

| 文件 | 职责 |
|---|---|
| `backend/apps/accounting/models.py` | 全部模型 |
| `.../audit.py` | `recordAccountingAudit` |
| `.../amounts.py` | 订单金额、余额的纯计算 |
| `.../ledger.py` | 台账查询与汇总 |
| `.../summary.py` | 月度和年度损益 |
| `.../serializers.py` | 入参校验和输出 |
| `.../views_ledger.py`、`views_costs.py`、`views_payroll.py`、`urls.py` | 接口 |
| `.../tests_*.py`、`tests_base.py` | 测试 |
| `frontend/src/api/accounting.js` | 接口函数 |
| `frontend/src/i18n/accounting.zh-CN.js`、`accounting.ko-KR.js` | 词条（并入 `i18n/index.js`） |
| `frontend/src/views/accounting/AccountingLayout.vue` | 年份、页签、卡片 |
| `.../LedgerView.vue`、`PaymentDialog.vue` | 台账 |
| `.../MonthView.vue`、`SalesPanel.vue`、`ExpensePanel.vue`、`PayrollPanel.vue` | 月度录入 |
| `.../SummaryView.vue`、`BarCompareChart.vue` | 年度合计 |
| `.../AttachmentBox.vue` | 凭证上传、下载、删除（四处共用） |

---

### Task 1: app 骨架、模型、审计

**Files:**
- Create: `backend/apps/accounting/{__init__,apps,models,audit,urls,tests_base,tests_audit}.py`、`migrations/`
- Modify: `backend/config/settings.py`（INSTALLED_APPS 加 `"apps.accounting"`）、`backend/config/urls.py`（`path("api/accounting/", include("apps.accounting.urls"))`）、`backend/apps/console/export_views.py`

**Interfaces — Produces:**
- `OrderLedger(order O2O CASCADE related_name="ledger", amount_override null, note Text, settled bool=False, settled_at null, settled_by FK null)`
- `Payment(order FK PROTECT related_name="payments", paid_on date, amount, note char200, created_by)`
- `ShipmentRecord(order FK CASCADE related_name="shipment_records", shipped_on date, quantity PositiveInteger)`
- `MonthlySales(year, month, sales_amount, sales_cost, note)`，`(year, month)` 唯一
- `Expense(category, spent_on date, description char200, amount)`；`Expense.Category`: `rent`、`sample`、`defect`、`other`
- `Employee(name char100, group, active=True)`；`Employee.Group`: `management`、`production`
- `MonthlyPay(employee FK PROTECT, year, month, amount, group)`，`(employee, year, month)` 唯一
- `Attendance(employee FK PROTECT, work_date, clock_in Time null, clock_out Time null, break_minutes=0, status)`，`(employee, work_date)` 唯一；status: `normal`、`overtime`、`leave`、`absent`
- `AccountingAttachment(owner_type, owner_id, file upload_to="accounting/%Y/%m/", original_name, size, uploaded_by, created_at)`；owner_type: `payment`、`sales`、`expense`、`pay`
- `recordAccountingAudit(request, kind: str, instance, before: dict, after: dict, *, action, order=None)` → `recordAuditChanges(..., target_type=f"accounting_{kind}")`
- `tests_base.AccountingTestCase`：`self.admin`、`self.staff`(purchase)、`self.buyer`(customer)、`self.client`(APIClient，默认 admin)、`self.makeOrder(order_no, quantity=100, start_date=date(2026,3,10), **kw)`

- [ ] 写测试 `test_audit_export_hides_accounting_values`：记一条 `accounting_payment` 审计（amount None→"500.00"），调 `apps.console.export_views._rows("audit-logs","zh-CN",qs)`，断言该行含 `"accounting_payment"` 且整行不含 `"500"`；另一条 `order` 审计的变更仍导出。
- [ ] `TEST apps.accounting.tests_audit`，应失败。
- [ ] 建模型、迁移、`audit.py`；`_rows` 中 `target_type` 以 `accounting_` 开头时变更列写 `""`。
- [ ] 测试通过；`makemigrations --check` 无差异。提交 `feat: 会计模块模型与审计`。

### Task 2: 订单金额与台账接口

**Files:** Create `amounts.py`、`ledger.py`、`serializers.py`、`views_ledger.py`、`tests_amounts.py`、`tests_ledger.py`；Modify `urls.py`

**Interfaces — Produces:**
- `amounts.piAmount(order) -> tuple[Decimal | None, str]`：第二项 `"confirmed" | "draft" | ""`。取 id 最大的**已确认且有明细**的 PI；没有则最大的有明细的草稿。金额用 `apps.proformas.serializers.computeSummary(p)["total"]`（不含运费）。
- `amounts.orderAmount(order) -> tuple[Decimal | None, str]`：第二项 `"manual" | "pi" | "pi_draft" | ""`。`amount_override` 优先（0 也算手填）。
- `ledger.buildLedger(year_from: int, year_to: int, customer_id: int | None) -> dict`
- `ledger.orderDate(order) -> date`：`start_date or localdate(created_at)`。样品单排除。
- 接口（前缀 `/api/accounting/`）：
  - `GET ledger/?year_from&year_to&customer` → `{groups:[{customer_id, customer_name, rows, subtotal}], totals}`
  - `PATCH ledger/<order_id>/`：`{amount_override: str|null, note: str}`
  - `POST ledger/settle/`：`{order_ids:[int], settled: bool}` → `{updated: n}`
- row 字段：`order_id, order_no, order_date, customer_name, name, cover_image_url, quantity, amount, amount_source, paid, balance, settled, paid_on, shipments:[{id, shipped_on, quantity}], stage_shipped_on, shipped_qty, unshipped_qty, delivery_date, note, payment_count`
- totals：`order_amount, received, outstanding, overpaid, count, quantity, shipped_qty, unshipped_qty, balance`
- subtotal：`amount, paid, balance, quantity, shipped_qty, unshipped_qty, count`

规则：`balance = amount − paid`，`amount` 为空或 `settled` 时为 `null`；`outstanding` = 正 balance 之和；`overpaid` = 负 balance 绝对值之和；`stage_shipped_on` 仅在没有出货批次时给值（`apps.orders.attention.shippingEnteredDateMap`）。查询须预取，订单数翻倍时查询次数不变。

- [ ] 测试 `tests_amounts`：
  - `test_latest_confirmed_pi_wins`：确认 PI(10×5.00)、之后的草稿(10×9.00) → `(Decimal("50.00"), "pi")`
  - `test_draft_used_when_no_confirmed` → source `"pi_draft"`
  - `test_pi_without_items_ignored` → `(None, "")`
  - `test_override_beats_pi`：override `0` → `(Decimal("0"), "manual")`
  - `test_freight_not_included`：`freight_amount=100`、明细合计 50 → `50.00`
- [ ] 测试 `tests_ledger`：
  - `test_balance_outstanding_and_overpaid`：三单金额 100/100/100，收款 40、130、0 → `outstanding="160.00"`、`overpaid="30.00"`、`received="170.00"`
  - `test_settled_excluded_from_outstanding`：标记后 row `balance is None`、`settled True`，`order_amount` 不变
  - `test_amount_missing_with_payment`：`received` 含该笔，`outstanding` 不含
  - `test_year_uses_start_date_and_later_payment_counts`：2026 订单 2027 年收款，`year_from=year_to=2026` 时 paid 含该笔
  - `test_sample_orders_excluded`
  - `test_non_admin_forbidden`：staff、buyer 对三个接口均 403
  - `test_query_count_stable`：`assertNumQueries` 2 单与 6 单相同
- [ ] 运行确认失败 → 实现 → 通过。`PATCH` 和 `settle` 记审计（kind `ledger`，带 order）。提交 `feat: 订单台账接口`。

### Task 3: 收款、出货批次、订单删除保护

**Files:** Modify `views_ledger.py`、`serializers.py`、`urls.py`、`backend/apps/orders/views.py`(`destroy`)；Create `tests_payments.py`

**Interfaces — Produces:**
- `GET|POST ledger/<order_id>/payments/`；`PATCH|DELETE payments/<id>/`：`{paid_on, amount, note}`
- `POST ledger/<order_id>/shipments/`；`PATCH|DELETE shipments/<id>/`：`{shipped_on, quantity}`
- 错误码 `ACCOUNTING_ORDER_HAS_PAYMENTS`（409，message「该订单有收款记录，请先删除收款」）

- [ ] 测试：
  - `test_payment_crud_updates_ledger_and_audits`
  - `test_payment_rejects_zero_and_negative` → 400
  - `test_shipment_rejects_zero`；`test_over_shipment_allowed`：订单 100、批次 120 → `unshipped_qty == -20`
  - `test_stage_date_only_without_batches`
  - `test_delete_order_with_payment_returns_409`（走 `DELETE /api/orders/<id>/`，订单仍在，且**不**写订单删除审计）
  - `test_delete_order_without_payment_ok`
- [ ] 实现：`destroy` 在写审计**之前**检查 `order.payments.exists()`。再 grep 其他会级联删除订单的路径（管理命令、客户删除），确认 PROTECT 不会在那里变成 500。
- [ ] `TEST apps.accounting` 和 `TEST apps.orders` 通过。提交 `feat: 收款与出货批次`。

### Task 4: 月度销售、费用、凭证附件

**Files:** Create `views_costs.py`、`tests_costs.py`、`tests_attachments.py`；Modify `urls.py`、`Caddyfile`

**Interfaces — Produces:**
- `GET|PUT sales/<year>/<month>/`：`{sales_amount, sales_cost, note}`；GET 返回 `{record|null, reference:{order_amount, received, shipped_qty, gross_margin}}`。`gross_margin = (销售额−销售成本)/销售额`，四位小数字符串，销售额 0 或无记录时 `null`。
- `GET expenses/?year&month&category`、`POST expenses/`、`PATCH|DELETE expenses/<id>/`：`{category, spent_on, description, amount}`
- `GET|POST attachments/?owner_type&owner_id`、`DELETE attachments/<id>/`、`GET attachments/<id>/download/`
- 上传限图片、PDF、xlsx、xls、csv、docx、doc；单个 ≤ 20 MB。
- 附件序列化**不返回文件 URL**，只有 `id, original_name, size, created_at`。下载走带登录的接口（`FileResponse`，`as_attachment=True`）。

为什么：`Caddyfile` 里 `/media/*` 除订单附件外是公开静态目录，凭证不能靠链接保护。

- [ ] 测试：
  - `test_put_sales_creates_then_updates`（年月唯一）
  - `test_reference_figures`：订单金额按下单月、收款按 `paid_on` 月、出货按 `shipped_on` 月
  - `test_gross_margin_zero_sales_is_null`
  - `test_expense_filter_by_month_and_category`
  - `test_upload_download_delete`：列表响应里没有 `"url"` 和 `/media/`
  - `test_upload_rejects_exe_and_oversize`
  - `test_download_requires_admin`：staff 403、未登录 401
  - `test_deleting_owner_removes_attachments`（payment、expense）
- [ ] 实现；`Caddyfile` 的 `@stage_media` 匹配加上 `/media/accounting/*`。文件删除用 `apps` 里现有的提交后删除存储文件的做法（见 `boms/views.py` 的 `scheduleStorageDeletesAfterCommit`）。
- [ ] 通过后提交 `feat: 月度销售、费用与凭证`。

### Task 5: 员工、工资、考勤

**Files:** Create `views_payroll.py`、`tests_payroll.py`；Modify `serializers.py`、`urls.py`

**Interfaces — Produces:**
- `attendanceHours(clock_in, clock_out, break_minutes, status) -> Decimal`：`leave`/`absent` 或缺时间为 0；`clock_out <= clock_in` 按跨天加 24 小时；结果不小于 0，一位小数。
- `GET payroll/<year>/<month>/` → `{employees:[{id, name, group, active, pay:{id, amount}|null, records:[{id, work_date, clock_in, clock_out, break_minutes, status, hours}], days, hours}], totals:{management, production, labor}}`。列出在职员工，以及当月有工资或考勤的停用员工。
- `POST employees/`、`PATCH|DELETE employees/<id>/`（有工资或考勤时 DELETE 改为停用）
- `PUT payroll/<year>/<month>/<employee_id>/`：`{amount}`，保存时把员工当时的 `group` 写进 `MonthlyPay`
- `POST attendance/`、`PATCH|DELETE attendance/<id>/`

- [ ] 测试：
  - `test_hours_normal`：08:30–17:30 休 60 → `8.0`
  - `test_hours_overnight`：22:00–06:00 休 0 → `8.0`
  - `test_hours_leave_is_zero`
  - `test_duplicate_day_rejected` → 400
  - `test_pay_group_snapshot`：11 月存工资后改员工类别，11 月 totals 不变
  - `test_delete_employee_with_history_deactivates`
  - `test_non_admin_forbidden`
- [ ] 实现 → 通过 → 提交 `feat: 工资与考勤`。

### Task 6: 损益汇总接口

**Files:** Create `summary.py`、`tests_summary.py`；Modify `views_costs.py`、`urls.py`

**Interfaces — Produces:**
- `GET summary/?year=Y` → `{year, months:[12 项], totals, previous:{months, totals}, yoy:{sales, profit}}`
- 月份项：`month, sales, sales_cost, management, production, labor, rent, sample, defect, other, total_cost, profit, has_sales`
- `labor = management + production`；`total_cost = sales_cost + labor + rent + sample + defect + other`；`profit = sales − total_cost`
- `yoy`：只比较本年 `has_sales` 的月份与上年同月；上年合计为 0 时 `null`；值为四位小数字符串。上年为负时按 `(本年−上年)/|上年|`。

- [ ] 测试：`test_month_formulas`（销售 1000、成本 400、工资 100+50、租金 30、样品 20、不良 10、其他 5 → `total_cost="615.00"`、`profit="385.00"`）、`test_yoy_same_months_only`、`test_yoy_null_without_previous`、`test_profit_yoy_with_negative_previous`。
- [ ] 实现 → `TEST apps.accounting` 全过 → 提交 `feat: 损益汇总接口`。

### Task 7: 前端框架

**Files:** Create `api/accounting.js`、`i18n/accounting.{zh-CN,ko-KR}.js`、`views/accounting/{AccountingLayout,AttachmentBox}.vue`；Modify `router/index.js`、`views/AppLayout.vue`、`i18n/index.js`

**Interfaces — Produces:**
- 路由 `/accounting`（`meta.admin`），子路由 `ledger`（默认）、`summary`、`month/:month`；年份放查询参数 `?year=`，月内子页 `?tab=sales|payroll|rent|sample|defect|other`。
- 菜单：`business` 组末尾加 `auth.isAdmin && { to: '/accounting', label: t('nav.accounting') }`（韩文「회계 관리」）。
- `AccountingLayout`：标题、年份选择（当前年与往前 4 年）、页签「订单台账 / 合计 / 1–12 月」、四张卡片（销售额、管理利润、人工成本、总成本；月页签显示该月，其余显示全年）。子页保存后 `emit('changed')`，布局重新取 summary。
- `AttachmentBox` props：`ownerType`, `ownerId`（为空时提示先保存）；下载用 blob 接口配合 `utils/fileDownload.js`。
- 词条命名空间 `accounting.*`。

- [ ] 实现；`npm run build` 通过。
- [ ] 浏览器：管理员能进；`purchase` 账号看不到菜单，访问 `/accounting` 跳回订单页。提交 `feat: 会计管理页面框架`。

### Task 8: 订单台账页面

**Files:** Create `views/accounting/{LedgerView,PaymentDialog}.vue`

按 `Accounting.dc.html` 的列和顺序；一单多批次时出货日和数量在单元格内分行。客户、起始年度、截止年度筛选；四个台账汇总数（订单总额、累计收款、未收款、超额收款）；客户小计、末行合计。
原型之外、规格要求的部分：金额单元格可手填和清除（橙色；自动值蓝色，草稿标「草稿」）；勾选列 + 「标记已结清 / 撤销」按钮，以及「下单日期早于」筛选框（选中后一键勾选这些行），确认框写明单数；出货批次的增删改放在登记弹窗里，收款在上、出货在下。

- [ ] 实现；`npm run build`。
- [ ] 浏览器核对：登记一笔收款后行、小计、汇总一起变化；上传并下载一张凭证；批量标记 2 单后“未收款”减少相应数额；中韩文、1440 和 420 宽无超宽、控制台无错。提交 `feat: 订单台账页面`。

### Task 9: 月度录入页面

**Files:** Create `views/accounting/{MonthView,SalesPanel,ExpensePanel,PayrollPanel}.vue`

按 `AccountingSales/Expense/Pay.dc.html`。`ExpensePanel` 一个组件按 `category` 复用四次；添加费用的默认日期是所选月份（本月则今天，否则该月 1 日）。工资按类别分组、可展开考勤。有未保存修改时切换页签要提示。

- [ ] 实现；`npm run build`。
- [ ] 浏览器核对：每类录一条并传凭证，卡片数字随之变化；中韩文、两种宽度无超宽无报错。提交 `feat: 月度录入页面`。

### Task 10: 年度合计页面与总验收

**Files:** Create `views/accounting/{SummaryView,BarCompareChart}.vue`

按 `AccountingSummary.dc.html`：两张对比图（销售、利润，本年与上年；利润可为负，柱向下画）、同比、1–12 月损益表加合计列（窄屏表格内横向滚动）。

- [ ] 实现；`npm run build`。
- [ ] 总验收：`TEST apps`（全量）0 失败；重建本地容器 `docker compose up -d --build backend worker scheduler frontend`（迁移随启动执行）；用管理员走一遍五个页面，用 purchase 账号确认接口 403；`curl http://localhost/media/accounting/x` 经 Caddy 返回 403（本地无 Caddy 时说明未验证）。
- [ ] 删除验收时录的测试数据。提交 `feat: 年度合计与损益页面`。
