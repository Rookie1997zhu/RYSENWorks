---
name: 单据表格Excel式操作
overview: 可行。PI、BOM、出货单三张明细表继续使用现有表格，在上面补齐 Excel 常用操作：选中格、方向键、框选、复制、清空、对齐粘贴、下拉填充、撤销和右键插删行。PI 和 BOM 的照片列支持拖入和粘贴照片。纯前端改动，保存接口和导出的 Excel 不变，出货单不加照片列。
todos:
  - id: sheet-columns
    content: gridCells 改为按列标识定位，三面板提供 sheetColumns（含计算列、照片列、BOM 分组行规则、出货单随运输方式变化）
    status: completed
  - id: sheet-selection
    content: useSheetSelection：选中格、鼠标拖选、Shift 扩选，DOM class 高亮并在数据变化后重套
    status: completed
  - id: sheet-keys-copy
    content: 键盘：方向键、F2/Esc、Delete 清空、Ctrl+C 复制选区、Ctrl+D 选区向下填充
    status: completed
  - id: sheet-paste
    content: 粘贴按可见列对位并跳过计算/照片列、单值填满选区、预览显示跳过列
    status: completed
  - id: sheet-history-fill-menu
    content: useSheetHistory 撤销重做、下拉填充小方块、SheetContextMenu 右键插删行与清空
    status: completed
  - id: sheet-image-cell
    content: SheetImageCell：PI/BOM 照片拖入、多张向下填、剪贴板粘贴、Delete 移除、上传状态与 20MB 限制
    status: completed
  - id: sheet-wire-i18n
    content: 接入 PI/BOM/出货三面板，只读状态仅选中复制，快捷键提示，中韩文案
    status: completed
  - id: sheet-verify
    content: 前端构建、Docker 重建、浏览器逐项验收（含生成的 PI/BOM 文件带图）
    status: completed
isProject: false
---

# 单据表格 Excel 式操作

## 结论

可行，而且不用换表格组件。三张表已经有一部分 Excel 能力（上一轮录入体验改造做的）：

- Tab / Enter 跳格，Enter 在末行自动加行
- Ctrl+D 复制上一行同列，Ctrl+Delete 删行
- 从 Excel 复制一块区域，在表格里 Ctrl+V，弹预览后写入

和真正的 Excel 相比，还差这些：

- 没有「选中格」的概念，只能靠输入框焦点定位，照片格和计算列（金额、利润）选不中
- 方向键不能换格，不能框选多格，不能把一块区域复制出去或一次清空
- 粘贴按「可编辑列」的顺序对位，不按屏幕上看到的列。整表复制时，中间夹着金额、照片列就会错位
- 没有撤销、下拉填充和右键插入行
- PI / BOM 的照片只能点「上传」选文件，不能拖进来或粘贴

## 为什么不换电子表格组件

- 三张表的保存、重算、BOM 分组行、出货单按运输方式显示不同列，都建立在现有表格上。换组件等于这三块重写，导出的 Excel 也要重新核对。
- 现有明细行数很少，不需要大表格性能。
- 公式、合并单元格这类能力在单据里用不上，计算列本来就由系统算。

## 要做的操作

- **选中格和移动**：点一格出现选中框。方向键上下换行；左右在光标到文字头尾时换格。F2 进入编辑，Esc 取消。Tab / Enter 保持现在的录入节奏。
- **框选**：鼠标拖动、Shift+点击、Shift+方向键都能选中一块区域。计算列和照片格也能选中。
- **复制出去**：Ctrl+C 把选区按制表符复制，可以直接粘贴回 Excel。计算列复制数值，照片格为空。
- **清空**：选中多格按 Delete 清空可编辑格。计算列、分组行里没有的格子不动。
- **粘贴对齐**：Excel 区块按屏幕上看到的列对位。落在计算列、照片列上的那一列跳过，不再整体错位。预览弹窗列出写入的字段和跳过的列。一个值粘贴到多格选区时，填满整个选区（和 Excel 一样）。
- **下拉填充**：选区右下角出现小方块，往下拖复制值。Ctrl+D 在选区内向下填充首行。只复制，不做序列递增。
- **撤销 / 重做**：Ctrl+Z / Ctrl+Y 撤销粘贴、填充、清空、插删行和照片更换，保留最近 50 步。单格里打字仍用输入框自带的撤销。重新加载单据后清空历史。
- **右键菜单**：在上方插入行、在下方插入行、删除选中行、清空内容。PI / BOM 保留现有的上移、下移按钮。
- **照片（PI、BOM）**：
  - 从电脑文件夹把照片拖到某行照片格，直接上传替换。一次拖多张时，从该行开始往下每行一张，行不够自动补行，BOM 跳过分组行。
  - 选中照片格后 Ctrl+V 粘贴剪贴板里的图片，适用于截图、在浏览器或微信里「复制图片」、在 Excel 里复制单张图片。
  - 拖到上方时照片格高亮，上传时显示加载状态。选中照片格按 Delete 移除照片。
  - 只接受图片，单张超过 20MB 前端直接拒绝；上传后仍由后端压缩。

## 做不到的（浏览器限制，需要事先说明）

- 在 Excel 里连同图片一起复制多行再粘贴过来，只能带过来文字，图片进不来。照片需要逐张拖入或粘贴，或一次拖多张文件。
- 从别的网页把图片直接拖进来，多数只能拿到网址，拿不到图片本身；先保存或「复制图片」再粘贴。

## 实现方式

```mermaid
flowchart LR
  Columns["各面板列清单 sheetColumns"] --> Cells["单元格带列标识 data-sheet-col"]
  Cells --> Selection["useSheetSelection 选中与框选"]
  Selection --> Keys["useTableKeyboardNav 方向键 跳格"]
  Selection --> Ops["复制 清空 填充 右键"]
  Selection --> Paste["useTablePaste 按可见列对位"]
  Ops --> History["useSheetHistory 撤销重做"]
  Paste --> History
  ImageCell["SheetImageCell 拖入 粘贴 上传"] --> History
```

1. **按列定位单元格**：[frontend/src/utils/gridCells.js](frontend/src/utils/gridCells.js) 改为按列标识定位，不再按「第几个输入框」数。每个面板提供一份按屏幕顺序排列的列清单 `sheetColumns`，列类型分为文字、数字、计算、照片，并标明分组行可编辑哪些列；出货单的列清单随运输方式变化。输入框加 `data-sheet-col`（Element Plus 会传到内部输入框），计算列和照片格用可聚焦的包裹元素。
2. **选中与框选**：新增 `frontend/src/composables/useSheetSelection.js`，记录当前格和选区，处理鼠标拖选与 Shift 扩选。选中框用 DOM class 直接加到单元格上，不走表格重渲染；数据变化后重新套上。拖选时临时关闭文字选择。
3. **键盘**：扩展 [frontend/src/composables/useTableKeyboardNav.js](frontend/src/composables/useTableKeyboardNav.js)，加方向键、F2、Esc、Delete 清空、Ctrl+C。现有 Tab / Enter / Ctrl+D / Ctrl+Delete 保留，Ctrl+D 扩展为选区内向下填充。
4. **粘贴**：[frontend/src/composables/useTablePaste.js](frontend/src/composables/useTablePaste.js) 改为按可见列对位并跳过计算列和照片列，增加单值填满选区；剪贴板里是图片且选中照片格时，交给照片格处理。[frontend/src/components/PasteReviewDialog.vue](frontend/src/components/PasteReviewDialog.vue) 显示跳过的列。
5. **撤销和填充**：新增 `frontend/src/composables/useSheetHistory.js`，在批量操作前保存整张明细的快照，撤销后逐行重算。选区右下角加下拉填充小方块。
6. **右键菜单**：新增 `frontend/src/components/SheetContextMenu.vue`。
7. **照片格**：新增 `frontend/src/components/SheetImageCell.vue`，处理预览、拖入、粘贴、上传、移除。PI / BOM 的 `uploadRowImage` 改成接收文件本身，照片列换成这个组件。
8. **接入三张表**：[frontend/src/components/ProformaInvoicePanel.vue](frontend/src/components/ProformaInvoicePanel.vue)、[frontend/src/components/BomPanel.vue](frontend/src/components/BomPanel.vue)、[frontend/src/components/ShipmentPanel.vue](frontend/src/components/ShipmentPanel.vue) 提供列清单、插删行函数和批量写入后的重算。只读状态（客户角色或无编辑权限）只允许选中和复制。表格上方加一行快捷键提示。
9. **文案**：右键菜单、照片拖入提示、快捷键说明、跳过列提示，中韩两份同时补。

不改后端、保存接口和导出的 Excel。

## 风险

- **方向键和文字编辑冲突**：左右键只在光标到头尾时才换格，上下键在单行输入框里没有原生用途，冲突小。多行备注如果以后改成多行输入框，上下键要让给编辑。
- **选中框丢失**：表格因增删行重绘时，DOM 上加的 class 会丢，所以要在数据变化后重新套上。
- **撤销会留下没用的图片**：撤销照片更换后，已上传的图片仍在存储里，和现在点「移除」一样，不清理。
- **粘贴对齐规则变了**：从按可编辑列对位改为按可见列对位，老习惯只复制可编辑列的人，粘贴结果会不同。靠预览弹窗列出目标字段兜底。

## 验收

1. 三张表都能点选单元格，方向键换格，Shift+方向键、拖动、Shift+点击都能框选，计算列和照片格也能选中。
2. 框选 3 行 × 4 列按 Ctrl+C，粘贴到 Excel 后内容和位置一致。
3. 从 Excel 复制含金额列的整行区块，粘贴后文字和数字落到对应列，金额列不被覆盖，计算列立刻重算。
4. 一个值粘贴到 5 格选区，5 格都填上。选中多格按 Delete，只清空可编辑格。
5. 拖动下拉填充方块、Ctrl+D，都能向下复制；Ctrl+Z 能撤销粘贴、填充、清空、插删行。
6. 右键在上方和下方插入行、删除选中行都正常，BOM 分组行不被写入数据。
7. PI / BOM：从文件夹拖一张照片到某行，上传并替换；一次拖 3 张，从该行起往下各一张；截图后选中照片格按 Ctrl+V 能上传；Delete 能移除照片。保存后重新打开照片还在，生成的 PI / BOM 文件里带图。
8. 只读状态下能选中和复制，不能改、不能粘贴、不能拖图。
9. 韩文界面下右键菜单、提示、预览弹窗没有中文。
10. 前端构建通过，Docker 重建后在浏览器里走一遍上面各项。

## 工作量

约 7 人日：列定位与选中 2 天，键盘、复制、清空、粘贴对齐 1.5 天，撤销、填充、右键 1.5 天，照片格 1 天，接入三张表、文案与验证 1 天。
