---
name: PI图片与Excel修复
overview: 修复生成 PI Excel 时残留样品图导致的 Excel 修复弹窗与“未上传仍有图”，并按现有 BOM 模式为 PI 明细 Picture 列补齐逐行图片上传/清除与导出嵌入。
todos:
  - id: clear-template-drawings
    content: 清理模板残留图 + load 后清空 ws._images，并清洗非法字符
    status: completed
  - id: pi-image-backend
    content: 新增 ProformaImage/迁移/上传 API/序列化与导出优先逻辑
    status: completed
  - id: pi-image-frontend
    content: Picture 列上传/清除 + API/i18n，对齐 BomPanel
    status: completed
  - id: pi-image-verify
    content: 补测试并验证无修复弹窗、无幽灵图、上传可嵌入
    status: completed
isProject: false
---

# 修复 PI Excel 残留图片与 Picture 上传

## 根因

1. **Excel 修复弹窗 + 未上传仍有图**  
   模板 [`backend/apps/proformas/templates/xlsx/proforma_invoice.xlsx`](backend/apps/proformas/templates/xlsx/proforma_invoice.xlsx) 从样表重建时仍内嵌 5 张样品产品图（`xl/media` + `drawing1.xml`，锚定 E17–E21）。`openpyxl` 加载模板会带入这些图；[`document_builder.py`](backend/apps/proformas/document_builder.py) 的 `insert_rows` 不会重排旧锚点，再叠加新图时还可能出现 `cNvPr id` 重复，触发 Excel「修复 drawing1.xml / sheet1.xml 字符串」。

2. **Picture 列无法上传**  
   [`ProformaInvoicePanel.vue`](frontend/src/components/ProformaInvoicePanel.vue) 的 Picture 列仅为只读 `el-image`；图片只能来自 `StockItemPicker`。后端 `_writeItemImages` 也只读 `stock_item.image`。而 BOM 已有完整「明细图上传」范式可复用。

```mermaid
flowchart LR
  subgraph before [当前问题链路]
    T[模板残留5张样图] --> L[load_workbook]
    L --> I[insert_rows 锚点错位]
    I --> X[生成文件含幽灵图 / drawing 损坏]
  end
  subgraph after [修复后]
    C[清空模板绘图与 ws._images] --> W[仅按明细图或物料图写入]
    U[Picture 列上传 ProformaImage] --> W
  end
```

## 修复步骤

### 1. 清除模板残留绘图（解决弹窗 + 幽灵图）

- 用脚本/ZIP 剥离模板中的 `xl/media/*`、`xl/drawings/*`、sheet 的 `<drawing>` 关系；或在 Excel 中删图另存。
- 在 [`document_builder._loadTemplate`](backend/apps/proformas/document_builder.py) 加载后兜底（对齐 BOM [`_build_bom_template.py`](backend/apps/boms/_build_bom_template.py)）：
  - `ws._images = []`
  - 必要时清空 `_drawing`
- 写入用户文本前用 `openpyxl.cell.cell.ILLEGAL_CHARACTERS_RE` 清洗（降低 sheet1 字符串修复连带风险）。

### 2. 按 BOM 模式补 PI 明细图上传

后端（对齐 [`apps/boms`](backend/apps/boms)）：

- 新增 `ProformaImage`（`ImageField` → `proforma_images/%Y/%m/`），`ProformaInvoiceItem.image` 可空 FK。
- 迁移：`proformas` 新增表/字段。
- API：`POST /api/proforma-invoices/{id}/images/`（multipart，校验图片类型与订单写权限）；序列化支持 `image_id` / `image_url`；保存明细时解析归属、孤儿图 GC。
- [`_writeItemImages`](backend/apps/proformas/document_builder.py)：优先 `item.image.file`，否则 `stock_item.image`；无图则不嵌入。

前端（对齐 [`BomPanel.vue`](frontend/src/components/BomPanel.vue) 图片列）：

- Picture 列增加 `el-upload` / 清除按钮；调用新上传 API，回写 `image_id` + `image_url`。
- `buildPayload` 提交 `image_id`；i18n 补 `uploadImage` / `removeImage`（中韩）。
- API 封装补到 [`frontend/src/api/index.js`](frontend/src/api/index.js)。

### 3. 回归验证

- 模板加载后 `len(ws._images)==0`；无图明细生成的 xlsx 无 drawing/media。
- 有上传图 / 仅物料图 / 无图三种行生成正常，Excel 打开无修复弹窗。
- 面板可上传、预览、清除；保存后再生成 Excel 嵌入正确。
- 跑现有 `apps.proformas` 测试并补：无图不嵌入、上传图优先于物料图、模板无残留图断言。

## 明确不做

- 不改客户可见打印区逻辑（仍为 A:J）。
- 不把图片写入客户主档；PI 图仅属当前 PI。
- 不清理未注册的死目录 `proformas/proformas/`（与本次无关，可另开任务）。
