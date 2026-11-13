---
name: 一键Ordersheet
overview: 在订单阶段新增「一键 Ordersheet」（镜像一键 PI：草稿编辑 + 按客户模板生成 xlsx + 文档区预览下载）；新建 PI / 出货单时，从最新 Ordersheet 自动带入一次共有字段（品名、型号、数量、图片），之后各改各的。
todos:
  - id: zone-perm
    content: DisplayZone 增 ORDERSHEET + orders 迁移；权限注册 ordersheet.* 与模块文案
    status: completed
  - id: backend-app
    content: 新建 ordersheets app：models/迁移/serializers/views/urls/tasks/admin 与注册
    status: completed
  - id: template-builder
    content: 清洗模板 ordersheet_template.xlsx + document_builder 生成与挂附件
    status: completed
  - id: prefill
    content: prefill.py 共享带入；PI/出货单 create 支持 prefill_from_ordersheet（含图片复制）
    status: completed
  - id: frontend-panel
    content: API 层 + OrdersheetPanel.vue + StageWorkbench 挂载 + PI/出货单 createBlank 传 flag
    status: completed
  - id: i18n
    content: ordersheet.* 中韩文案及带入提示
    status: completed
  - id: tests-check
    content: 后端测试（API/文档/带入）、manage.py check、迁移、前端 build
    status: completed
isProject: false
---

# 一键 Ordersheet

## 目标与范围

**做**
- 订单阶段面板新增「一键 Ordersheet」，放在一键 PI 上方（Ordersheet 先于 PI 制作）。
- 新建后端 app `ordersheets`：表头 + 明细 + 行图，按模板生成 xlsx，挂到订单阶段文档区，支持预览、下载、删除。
- 新建 PI、新建出货单时，从该订单**最新一张** Ordersheet 一次性带入共有字段；之后三张单据互不影响。
- 权限 `ordersheet.view/create/edit/delete`，默认值与 PI 相同。

**不做**
- 不做实时双向同步。
- 只有 Ordersheet 有的字段不带出：备品数量、备注链接、Design Issue、表头 Note。
- 出货单不带型号（出货单没有对应字段）。
- 不做导入已有 Ordersheet xlsx（BOM 有这个能力，本轮不做）。

## 字段映射（已确认）

- **Ordersheet 明细**：`description` 品名、`model_no` 型号、`quantity` 数量、`spare_quantity` 备品、`image` 图片、`note_link` 备注/链接
- **带入 PI 明细**：`description` 写入 `model_name`，`model_no` 写入 `specification`，`quantity` 写入 `quantity`（只带订购数量），`image` 复制为 `ProformaImage`；价格类字段留空
- **带入出货单明细**：`description` 写入 `description`，`quantity` 写入 `quantity`，`image` 复制为 `ShipmentPhoto` 并挂到 `product_photo`
- **Ordersheet 表头**：`customer_display`（默认「客户名(最终客户名)」）、`order_date`（默认订单开始日期，没有则取今天）、`export_date`（默认订单交货日期）、`note`、`design_issue`；订单号直接取 `order.order_no`

```mermaid
flowchart LR
  OS["Ordersheet 明细"] -->|"新建 PI 时带入一次"| PI["PI 明细"]
  OS -->|"新建出货单时带入一次"| SH["出货单明细"]
  OS --> XLSX["Ordersheet xlsx"]
```

## 实现步骤

### 1. 订单附件分区与权限
- 在 [backend/apps/orders/models.py](backend/apps/orders/models.py) 的 `StageAttachment.DisplayZone` 中增加 `ORDERSHEET = "ordersheet"`，并新增迁移 `0022_attachment_display_zone_ordersheet.py`（仿照 `0017`）。文件区已只显示 `panel` 分区，生成件不会混进去。
- 在 [backend/apps/common/permission_registry.py](backend/apps/common/permission_registry.py) 的 `PERMISSIONS` 中加 4 行，默认值与 `pi.*` 相同：`view=_all(True)`，`create/edit/delete=_all(False)`，`depends_on="ordersheet.view"`。
- 补齐权限矩阵的模块名中韩文案：[frontend/src/i18n/zh-CN.js](frontend/src/i18n/zh-CN.js)、`ko-KR.js` 约 818 行（与 `pi/bom/shipment` 并列），以及 `console.*.js` 对应处。

### 2. 后端 app `backend/apps/ordersheets/`（结构镜像 `proformas`）
- `apps.py` 设 `label="ordersheets"`；在 [backend/config/settings.py](backend/config/settings.py) 注册，在 [backend/config/urls.py](backend/config/urls.py) 中 `include`。
- `models.py`
  - `Ordersheet`：`order`（`related_name="ordersheets"`）、`customer_display`、`order_date`、`export_date`、`note`、`design_issue`、`status`、`generation_status`、`generation_error`、`created_by`、时间戳。
  - `OrdersheetImage`：`upload_to="ordersheet_images/%Y/%m/"`。
  - `OrdersheetItem`：`line_no`、`description`、`model_no`、`quantity`（Decimal 12,4）、`spare_quantity`（Decimal 12,4）、`note_link`（Char 500）、`image`（外键，`SET_NULL`）。
- `migrations/0001_initial.py`，依赖 orders `0022`。
- `serializers.py`：照抄 PI 的 `_resolveImage` / `_gcOrphanImages` / `_syncItems`（upsert）；`create` 时为表头填默认值（客户显示名、订单日期、出口日期）。
- `views.py`：列表/创建、详情（含审计快照）、生成文档、图片上传、文档列表、文档删除。使用 `getOrderForUser` 和 `permission_map`；图片压缩复用 `apps.boms.serializers.compressUploadedImage`。
- `urls.py`：`orders/<id>/ordersheets/`、`orders/<id>/ordersheet-documents/`、`ordersheet-documents/<id>/`、`ordersheets/<id>/`、`.../images/`、`.../generate-document/`。
- `tasks.py`：`enqueue_ordersheet_document_generation`，进 RQ 的 `"pdf"` 队列，参数与 PI 相同。
- `admin.py`：注册表头，明细做 inline。

### 3. 模板与 document_builder
- 由用户提供的 [RY-DL-HM-26-001X ... 35SET.xlsx](RY-DL-HM-26-001X%20HKM(HONG%20KYUNG%20MIN)%20LIGHT%20STICK%20PART%2035SET.xlsx) 清洗出 `backend/apps/ordersheets/templates/xlsx/ordersheet_template.xlsx`：只保留 `Sheet1 (2)`，清空 D2:H2 与第 5~6 行的样例值，删除样例图片，删除 Sheet2/Sheet3，保留合并单元格、列宽和打印区域。用一次性脚本 `_build_ordersheet_template.py` 生成（同 BOM 做法）。
- `document_builder.py`
  - 表头写入 `D2` 客户、`E2` 订单号、`F2` 订单日期、`G2` 出口日期、`H2` Note（H2:I2 合并）。
  - 明细从第 5 行开始，按明细数量插行并复制第 5 行样式（复用 PI 的 `_ensureItemRows` 思路）。每行：`A` 序号、`B` 品名（B:C 合并）、`D` 图片、`E` 型号、`F` 数量、`G` 备品、`H` 备注/链接（H:I 合并）。
  - Design Issue 标签行和 A:I 合并的文本块跟随明细整体下移，写入 `design_issue`。
  - 图片用 `materializeStorageFile` + `ws.add_image` 贴到 `D{row}`。
  - 打印区域更新为 `A1:I{最后一行}`。
  - `generateAndAttachOrdersheetDocument`：采用 PI 的「先删旧件再生成」策略，文件名带 `[ordersheet:{id}]` 标记；写入 `StageAttachment(stage=ORDER, display_zone=ORDERSHEET)` 后调用 `enqueue_attachment_pdf_conversion`。

### 4. 带入 PI 与出货单（只在新建时执行一次）
- 新建共享函数 `backend/apps/ordersheets/prefill.py`：
  - `latestOrdersheetFor(order)`：取该订单 id 最大的 Ordersheet，只取有明细的。
  - `copyImageFile(src_image, dest_model, owner)`：读取源图片，另存一份到目标图片模型（PI 存 `ProformaImage`，出货单存 `ShipmentPhoto`）。
  - `proformaItemsFromOrdersheet` / `shipmentItemsFromOrdersheet`：按上面的映射生成明细字典。
- [backend/apps/proformas/serializers.py](backend/apps/proformas/serializers.py) 的 `create`：当 `context` 中 `prefill_from_ordersheet=True`、提交的 `items` 为空、且存在 Ordersheet 时，在同一事务里生成明细并复制图片。
- [backend/apps/logistics/serializers.py](backend/apps/logistics/serializers.py) 的 `create`：同样的条件触发；有 Ordersheet 时，用它的明细替换前端传来的默认行。
- 视图层从请求体读取可选的 `prefill_from_ordersheet` 并放进 `context`（字段可选，旧调用方不受影响）。
- 前端：[ProformaInvoicePanel.vue](frontend/src/components/ProformaInvoicePanel.vue) 的 `createBlank`（约 786 行）和 [ShipmentPanel.vue](frontend/src/components/ShipmentPanel.vue) 的 `createBlank`（约 875 行）在 payload 中加 `prefill_from_ordersheet: true`；出货单原来「订单名 + 订单数量」的默认行保留，作为没有 Ordersheet 时的兜底。

### 5. 前端
- [frontend/src/api/index.js](frontend/src/api/index.js) 新增 `ordersheetListApi / Create / Update / Delete / UploadImage / GenerateDocument / DocumentList / DocumentDelete`，统一走 `http`。
- 新建 `frontend/src/components/OrdersheetPanel.vue`，以 `ProformaInvoicePanel.vue` 为骨架、去掉价格和汇总：
  - 按钮「一键 Ordersheet / 编辑 Ordersheet」；多张时可选择；文档区可预览、下载、删除；生成状态轮询。
  - 编辑弹窗的表头表单：客户显示名、订单日期、出口日期、Note、Design Issue（多行文本）。
  - `UniverSheet` 列：序号（计算列）、品名、图片、型号、数量、备品、备注/链接。
  - footer：保存草稿 / 保存并确认 / 生成 Excel。
- [frontend/src/components/StageWorkbench.vue](frontend/src/components/StageWorkbench.vue)：在 PI 面板上方加 `<OrdersheetPanel v-if="stage === 'order' && auth.can('ordersheet.view')" ...>`。
- i18n：`zh-CN.js`、`ko-KR.js` 新增 `ordersheet.*` 命名空间（标题、按钮、字段、生成状态 `gen.*`、文档区、提示），PI/出货单补一条「已从 Ordersheet 带入」提示。

### 6. 测试与自检
- 后端 `tests_ordersheet_api.py`：增删改、权限、图片清理、生成任务入队（mock）。
- 后端 `tests_ordersheet_document.py`：渲染后断言表头单元格、明细行数、Design Issue 位置、附件分区为 `ordersheet`。
- 后端带入测试：
  - 有 Ordersheet 时新建 PI，带入品名/规格/数量/图片，价格为 0。
  - 新建出货单，带入品名/数量/产品照片，`art_no` 为空。
  - 没有 Ordersheet 时行为不变。
  - 图片是独立副本：删除 Ordersheet 图片不影响 PI。
- `python manage.py check`、迁移、`npm run build`；部署后在 test1 账号走一遍：建 Ordersheet → 生成 Excel → 新建 PI / 出货单确认带入。

## 风险与缓解
- **图片复制失败**（OSS 读取异常）：跳过该图片并记录 warning，不阻断新建；明细其余字段照常带入。
- **一张订单有多张 Ordersheet**：固定取最新一张，并在提示文案里写明。
- **模板插行后合并区错位**：document_builder 测试断言 Design Issue 合并区和打印区域。
- **新增 `DisplayZone` 枚举值**：只是加选项的迁移，不影响已有数据。

## 验收标准
1. 有 `ordersheet.view` 的用户，在订单阶段 PI 上方能看到「一键 Ordersheet」；没有 create/edit 权限时只读。
2. 生成的 xlsx 版式与模板一致：表头 5 项、明细 7 列、行图在 D 列、Design Issue 位于明细下方；文件出现在 Ordersheet 文档区，不出现在普通文件区。
3. 已有 Ordersheet 时新建 PI：明细为品名 → Model、型号 → 规格、订购数量、图片，价格类为空；备品和备注链接没有带入。
4. 已有 Ordersheet 时新建出货单：明细为品名、数量、产品照片；没有型号和备品。
5. 带入后修改 Ordersheet，不影响已建的 PI 和出货单；没有 Ordersheet 时，PI 和出货单的新建行为与现在相同。
6. 新增文案中韩齐全；后端测试通过，`npm run build` 通过。
