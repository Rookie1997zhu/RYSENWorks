---
name: 三张单据换Univer
overview: 把 BOM、形式发票、出货单三张明细表的格子操作换成 Univer 表格引擎。表头、汇总、保存接口和后端都不变；先做一个共用的表格外壳，BOM 先上，验收后再迁 PI 和出货单，最后删掉旧的自研表格层。
todos:
  - id: univer-spike
    content: 技术验证：用 BOM 真实数据确认中韩界面、隐藏行标识列、只读拦截、插删行对回、OSS 图片显示与粘贴拦截、打包体积
    status: completed
  - id: univer-shell
    content: 新增 UniverSheet.vue（动态加载、创建销毁、界面收窄、冻结）和 useUniverItems.js（items 与工作表互转、只读拦截、计算列回写、图片上传）
    status: completed
  - id: univer-bom
    content: BomPanel 表格区换成 Univer，支持分组行，保存接口与汇总不变，部署让采购试用
    status: completed
  - id: univer-pi
    content: ProformaInvoicePanel 表格区换成 Univer，仍放在 SheetFullscreen 内
    status: completed
  - id: univer-shipment
    content: ShipmentPanel 表格区换成 Univer，空运/海运切换时先读回再重建列
    status: completed
  - id: univer-cleanup
    content: 删除旧自研表格层与无用文案，补右键菜单中韩 key，镜像内构建并按验收项回归
    status: completed
isProject: false
---

# 三张单据明细表换成 Univer

## 范围

只换 [frontend/src/components/BomPanel.vue](frontend/src/components/BomPanel.vue)、[frontend/src/components/ProformaInvoicePanel.vue](frontend/src/components/ProformaInvoicePanel.vue)、[frontend/src/components/ShipmentPanel.vue](frontend/src/components/ShipmentPanel.vue) 里中间那块明细表。

不变的部分：
- 表头表单、客户与收货人选择、汇总区、「从库存选取」、保存、确认、生成 Excel。
- 各面板的 `buildPayload()` 和 `bomUpdateApi` / `proformaUpdateApi` / `shipmentUpdateApi`。保存仍是整表替换 `items`，后端零改动。
- 小程序 `miniapp/src/pages/bom-detail` 也用同一个 BOM 接口改明细。接口字段不变，所以不受影响。

调研结论：旧表格层（`useDocumentSheet`、`useSheetSelection`、`useSheetHistory`、`useTablePaste`、`useTableKeyboardNav`、`utils/gridCells.js`、`SheetTextCell`、`SheetImageCell`、`SheetContextMenu`、`styles/sheet-grid.css`）只被这三张面板使用，换完可以整体删除。

## 数据怎么流

Vue 里的 `form.items` 仍然是唯一的数据来源。Univer 只负责显示和编辑格子。

```mermaid
flowchart LR
  formItems["form.items"] -->|"打开时写入"| sheet["Univer 工作表"]
  sheet -->|"SheetValueChanged / 插删行"| readBack["按行读回 items"]
  readBack --> recalc["各面板 recalcRow"]
  recalc -->|"计算列回写, 标记为程序写入"| sheet
  recalc --> formItems
  formItems -->|"保存按钮"| payload["buildPayload 原样"]
  payload --> api["现有 PATCH 接口"]
```

## 共用外壳（新增）

**`frontend/src/components/UniverSheet.vue`**：只在编辑弹窗打开时用 `defineAsyncComponent` 动态加载 Univer，避免拖慢订单页首屏。

- 按 Univer 官方 Vue 写法：`onMounted` 创建，`onBeforeUnmount` 调 `dispose()`。实例不放进 `ref` / `reactive`，避免被 Vue 代理。
- 预设用 `@univerjs/presets`、`@univerjs/preset-sheets-core`、`@univerjs/preset-sheets-drawing`（单元格图片）。语言跟随系统：中文用 zh-CN，韩文用 ko-KR。
- 界面收窄成录入表：保留表头行列号和右键菜单；关掉公式栏、底部工作表标签和工具栏 ribbon；只有一个工作表。
- 高度由外层传入：BOM 和出货单用 `DocumentEditorShell` 的 `tableHeight`；PI 用 `SheetFullscreen` 的 `tableMaxHeight`。
- 首行是列标题，冻结首行和前两列（序号、名称）。

**`frontend/src/composables/useUniverItems.js`**：放 items 和工作表之间的转换，三张表共用。

- 列定义沿用各面板现有 `sheetColumns`（`key`、`type`、`groupEditable`、`display`、宽度），不重新设计。
- 最左边加一个隐藏列，存行标识：已有行用 `id`，新行用临时键，BOM 还带 `row_type`。插行、删行、拖动后按这一列把行对回原来的 `id`、`image_id`、`stock_item` 等不显示的字段。整行复制产生重复标识时，后出现的那行按新行处理，不带图片。
- 只读拦截：`BeforeSheetEditStart` 里对计算列、图片列、序号列，以及 BOM 分组行里除 `seq_no` / `part_name` 以外的列设 `cancel = true`。没有写权限时整表拦截，同时去掉插删行菜单。
- 写回：监听 `SheetValueChanged` 和行结构变化，读出变动的行，调用面板的 `recalcRow`，再把计算列写回工作表。程序写回时加一个标记，避免再次触发读回。
- 数字列：读回时沿用 `useTablePaste.js` 里的 `cleanNumber`（去千分位、去货币符号）。这个函数先搬进 `useUniverItems.js`，旧文件最后删除。
- 撤销、重做、复制粘贴、下拉填充、方向键、多选都用 Univer 自带，不再自己写。

**图片**（BOM、PI 各一列，出货单海运有两列）：
- 显示：打开时把行上的 `image_url` 用 `insertCellImageAsync(url)` 放进对应格子，行高按现有 64px 缩略图设置。
- 上传：右键菜单加「上传图片」「清除图片」。在图片列上粘贴或拖入图片文件时，在容器上先拦截，调用各面板现有的上传函数（`bomUploadImageApi` / `proformaUploadImageApi` / `shipmentPhotoUploadApi`），拿到 `id` 和地址后写回行，再放进格子。不把图片以 base64 存进表格。
- 签名地址会过期，所以每次打开都用接口返回的新地址重画，不缓存。

## 分步实施

1. **技术验证（半天到一天）**：在一个临时页面里用 BOM 的真实数据确认以下几点，任一项走不通就停下来再讨论：zh-CN / ko-KR 界面、隐藏列、`BeforeSheetEditStart` 拦截、插删行后能对回行、`insertCellImageAsync` 能显示 OSS 签名地址、图片列粘贴能被拦截、打包后体积和首次打开耗时可以接受。
2. **共用外壳**：完成 `UniverSheet.vue` 和 `useUniverItems.js`。
3. **BOM 先上**：替换 [frontend/src/components/BomPanel.vue](frontend/src/components/BomPanel.vue) 表格区。分组行用整行浅底色加粗显示，「添加分组」按钮保留，插入 `row_type: 'group'` 的行。`recalcRow`、汇总 `summary`、`buildPayload` 不动。让采购实际用一轮。
4. **形式发票**：替换 [frontend/src/components/ProformaInvoicePanel.vue](frontend/src/components/ProformaInvoicePanel.vue)，仍放在原来的 `SheetFullscreen` 里。`total` / `profit` / `percentage` 等仍由现有 `recalcRow` 算出后写回，数值以字符串提交保持不变。
5. **出货单**：替换 [frontend/src/components/ShipmentPanel.vue](frontend/src/components/ShipmentPanel.vue)。列会随空运或海运变化：切换运输方式时，先读回 items，再按新列重建工作表。航空包装照片仍在表外，不进表格。
6. **清理**：删除旧表格层文件和不用的 `sheet.*`、`paste.*` 中韩文案。补上新增的右键菜单文案（上传图片、清除图片）的中韩 key。

每一步完成后执行 `docker compose up -d --build frontend` 验证。后端不需要重新部署。

## 验收

1. 三张表都能用方向键、Enter、Tab 移动；双击或直接输入开始编辑；Ctrl+Z / Ctrl+Y 生效。
2. 从 Excel 复制多行多列，粘贴后落到对应列；金额、利润、箱数、CBM 等计算列立即更新，而且粘不进去。
3. 选中区域往下拉能填充；右键能在上方或下方插行、删行；保存后行顺序和内容与表格一致。
4. BOM 分组行只能改序号和名称，金额为空；保存后 `row_type` 不变。小程序打开同一张 BOM 仍能正常编辑。
5. 图片：能上传、粘贴、拖入、清除；保存后重新打开仍显示；复制整行不会带走别人的图片。
6. 没有编辑权限的账号只能看，不能改，也没有插删行菜单。
7. 出货单在空运和海运之间切换，已填数据不丢。
8. 订单列表、来料等其他表格不受影响；订单详情首屏不加载 Univer。
9. `npm run build`（镜像内）通过。

## 风险

- **体积**：Univer 加图片插件后约几 MB。只在编辑弹窗里动态加载，订单页不受影响。第一次打开编辑器会慢一点，验证时要测。
- **版本变化**：Univer 还在 0.x，接口会变。安装时锁定具体版本号，不用 `^`。
- **图片拦截**：粘贴、拖入的拦截依赖容器层事件。技术验证不通过时，退回只用右键「上传图片」。
- **公式**：用户在格子里输入公式时，读回的是计算结果。保存的是结果值，不是公式。
- **并发**：仍沿用现有整表替换保存。网页和小程序同时改同一张 BOM 时，后保存的覆盖前面的。这个行为和现在一样，不在本次范围内处理。
