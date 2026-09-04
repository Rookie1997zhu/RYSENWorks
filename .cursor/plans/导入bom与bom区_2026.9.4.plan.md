---
name: 导入BOM与BOM区
overview: 采购阶段「导入BOM」+ BOM 区已落地。BOM 区只保留文件列表/切换/下载/删除，预览走弹窗内 PdfViewer 展示转换后的 PDF（保留 Excel 内嵌图）。收尾修复了 .mjs MIME 导致 pdf.js 起不来、以及宽表被 A4 纵向切成多页两个问题。
todos:
  - id: be-zone-migration
    content: StageAttachment.DisplayZone 新增 BOM；迁移 0016；document_builder 生成物改用 BOM 区
    status: completed
  - id: be-bom-document-api
    content: BomDocumentListCreateView / DetailView（列表、导入跳过审核并入队转换、删除）与路由
    status: completed
  - id: fe-api
    content: bomDocumentListApi / bomDocumentImportApi / bomDocumentDeleteApi
    status: completed
  - id: fe-bom-panel-list
    content: BomPanel 头部「导入BOM」+ 下方 BOM 区列表（切换/下载/删除）骨架已落地
    status: completed
  - id: fe-i18n-base
    content: zh-CN / ko-KR bom 命名空间已补 import、documentZone 等基础文案
    status: completed
  - id: fe-preview-button
    content: 去掉 BOM 区内嵌 SheetJS/自动切 PDF；文件操作行新增「预览」按钮；弹窗内仅 PdfViewer 展示 preview_pdf_url
    status: completed
  - id: fe-preview-states
    content: 转换中/失败/无 preview_pdf_url 时预览按钮禁用或提示（复用 order.convertingWait / convertFailed）；轮询更新 conversion_status
    status: completed
  - id: fe-i18n-preview
    content: 补齐 bom.preview / bom.previewTitle 等中韩文案；清理仅内嵌预览用的多余 key（如 previewWithImagesLoading）
    status: completed
  - id: fe-cleanup-inline
    content: 删除 BomPanel 内 buildExcelPreviewHtml、documentPreviewHtml、自动升级 PDF、超时回退等内嵌预览逻辑
    status: completed
  - id: verify-preview
    content: 前端 build + 部署；采购阶段导入后点预览能看到带图 PDF；转换未完成时行为符合验收
    status: completed
  - id: fix-mjs-mime
    content: nginx.conf 为 .mjs 指定 application/javascript，修复 pdf.worker 被当作 octet-stream 导致「预览加载失败」
    status: completed
  - id: fix-preview-fallback
    content: BOM 预览对齐附件预览：PdfViewer @error 后改 iframe 兜底，慢加载提示新窗口打开 / 下载，不再直接关弹窗
    status: completed
  - id: fix-single-page-sheets
    content: Gotenberg 转换对 xlsx/xls 传 singlePageSheets=true；PdfViewer 初始缩放改「适应宽度」并加 canvas 上限保护
    status: completed
isProject: false
---

# 导入 BOM 与采购阶段 BOM 区（已完成）

## 一、最终形态

### 已实现

- `BomPanel` 头部「导入BOM」按钮，上传 `.xlsx / .xls / .csv`，走 BOM 专用接口跳过采购审核并入队 PDF 转换。
- `StageAttachment.DisplayZone.BOM` + 迁移 `0016`；一键BOM 生成物同样归入 BOM 区。
- BOM 区为「文件名 + 操作」列表：多文件切换、**预览**、下载、删除、空态、转换状态 hint。
- 预览走弹窗内 `PdfViewer`，展示 Gotenberg 转换后的 PDF，**保留 Excel 内嵌图片**。
- 转换中禁用预览并提示等待；转换失败提示可下载原件；PDF 渲染失败自动降级 iframe。

### 不做（维持边界）

- 不解析 Excel 写入 `Bom` / `BomItem`。
- 不改小程序。
- 不做 BOM 审核流 / 版本历史 / 库存联动。
- BOM 区不再维护「SheetJS 表格先行、再升级 PDF」的双轨内嵌逻辑（已废弃）。

## 二、交互定稿

```text
BOM 区
├─ 标题「BOM 区」
├─ [文件下拉] [预览] [下载] [删除]
└─ 当前文件名 + 转换状态文案（converting / convertFailed）
     └─ 不渲染表格 / 不内嵌 PDF

点击「预览」
└─ 先静默 loadDocuments 刷新签名 URL
└─ el-dialog（80% 宽，destroy-on-close，append-to-body）
   ├─ PdfViewer :url="preview_pdf_url"
   ├─ @error → 切 iframe 兜底（不关弹窗）
   └─ 8s 未 ready → 提示「新窗口打开 / 下载」
```

## 三、改动清单

### 后端

| 文件 | 改动 |
|------|------|
| [`models.py`](backend/apps/orders/models.py) | `DisplayZone.BOM` |
| [`0016_attachment_display_zone_bom.py`](backend/apps/orders/migrations/0016_attachment_display_zone_bom.py) | AlterField + 存量一键BOM文件归位（可反向） |
| [`boms/views.py`](backend/apps/boms/views.py) · [`urls.py`](backend/apps/boms/urls.py) | `BomDocumentListCreateView` / `BomDocumentDetailView` |
| [`document_builder.py`](backend/apps/boms/document_builder.py) | 生成物 `display_zone=BOM` |
| [`gotenberg_convert.py`](backend/apps/common/gotenberg_convert.py) | 新增 `buildConvertOptions()`，xlsx/xls 传 `singlePageSheets=true` |

### 前端

| 文件 | 改动 |
|------|------|
| [`api/index.js`](frontend/src/api/index.js) | `bomDocumentListApi` / `bomDocumentImportApi` / `bomDocumentDeleteApi` |
| [`BomPanel.vue`](frontend/src/components/BomPanel.vue) | 导入按钮、BOM 区列表、预览弹窗 + iframe 兜底；移除内嵌 SheetJS 与自动升级 PDF |
| [`PdfViewer.vue`](frontend/src/components/PdfViewer.vue) | 初始缩放改「适应宽度」（`fitScale` × `zoom`）、canvas 边长/像素上限保护、`max-width: none` |
| [`nginx.conf`](frontend/nginx.conf) | `.mjs` → `application/javascript` |
| [`zh-CN.js`](frontend/src/i18n/zh-CN.js) · [`ko-KR.js`](frontend/src/i18n/ko-KR.js) | `bom.preview` / `bom.previewTitle`；移除 `previewWithImagesLoading` |

## 四、收尾修复的两个缺陷

### 1. 预览加载失败（pdf.js worker MIME）

**现象**：点预览直接提示「预览加载失败」，后端几乎收不到 `purpose=preview` 请求。

**根因**：`pdf.worker.min-*.mjs` 在 nginx alpine 默认 `mime.types` 中无对应扩展名，响应 `Content-Type: application/octet-stream`，Chrome 拒绝将其作为 module worker 加载，`PdfViewer` 在拉 PDF 之前就抛错。

**排除项**：转换成功（`conversion_status=done`、`%PDF-1.7`、2MB）、预览接口 `200` + `application/pdf`、Range `206` 正常、本地未启用 OSS 直链。

**修复**：`nginx.conf` 为 `.mjs` 指定 `application/javascript`；BOM 预览补 iframe 兜底，避免单点失败直接关弹窗。

### 2. 宽表被切成多页

**现象**：BOM 表在 PDF 里按 A4 纵向分页，一张表被拆开、显示不全。改用 SheetJS 则丢失内嵌图片。

**根因**：Gotenberg LibreOffice 路由默认按每个 sheet 的纸张设置分页导出，原调用未传任何参数。

**修复**：xlsx/xls 转换时传 `singlePageSheets=true`，忽略纸张大小与打印区域，**每个 sheet 输出为完整一页**，页面尺寸随内容自适应。

**配套**：`PdfViewer` 原本写死 `scale = 1.2`，超大单页在该倍率下会超出浏览器 canvas 上限而渲染空白，故改为按容器宽度计算 `fitScale`，缩放按钮变为相对倍率，并对边长（16384px）与总像素（64M）做 clamp；canvas 的 `max-width: 100%` 会压扁画面，改为 `max-width: none` + 容器横向滚动。

**实测**（附件 63，3 个工作表的宽 BOM）：

```text
修复前：MediaBox 595×842pt（A4），横向被切多页
修复后：MediaBox 1867×2884pt / 1654×1888pt，共 3 页 = 3 个 sheet
一键BOM 生成物（附件 57）：1 页 1533×306pt，整表一页
```

## 五、数据流

```mermaid
flowchart LR
  Import["导入BOM / 一键BOM"] --> Att["StageAttachment zone=bom"]
  Att --> List["BOM 区列表"]
  Att --> Conv["Gotenberg singlePageSheets"]
  List --> PreviewBtn["预览按钮"]
  Conv --> PreviewBtn
  PreviewBtn -->|"done + preview_pdf_url"| Dialog["弹窗 PdfViewer"]
  Dialog -->|"@error"| Iframe["iframe 兜底"]
```

## 六、已知限制与残留风险

| 项 | 说明 |
|------|------|
| 隐藏工作表会被导出 | `singlePageSheets` 会忽略 shown/hidden 状态，隐藏表也占一页（附件 63 的 `PCB Ass'y` 即为此情况） |
| 单表超 1022 行可能截断 | LibreOffice 上游 bug；BOM 通常远低于此量。若命中，改用备选方案：openpyxl 预设 `fitToWidth=1` / `fitToHeight=0` / 横向 / A3，再交 Gotenberg |
| 存量 PDF 需重转 | 改参数不会自动重转历史文件；需重置 `conversion_status` 并重新 `enqueue_attachment_pdf_conversion` |
| 大文件转换耗时 | 转换中预览禁用 + `converting` 文案；`GOTENBERG_CONVERT_MAX_BYTES` 默认 20MB |
| 签名 URL 过期 | 打开预览前静默 `loadDocuments` 刷新 URL |

## 七、回归检查点

1. BOM 区有文件切换、预览、下载、删除；区内无表格、无内嵌 PDF 画布。
2. 转换中预览不可用；转换失败提示可下载原件。
3. 转换完成后预览弹窗内 PDF 可见，**Excel 内嵌图正常显示，表格不被横向切分**。
4. 关闭弹窗再次打开仍可正常加载。
5. 普通附件（非 BOM）的 PDF / 图片 / docx 预览未回归。
6. 浏览器 Network 中 `pdf.worker.min-*.mjs` 的 `Content-Type` 为 `application/javascript`。
7. 导入 / 一键BOM / 权限 / 不进文件区审核等能力不回退。
8. 中韩文案无硬编码；`manage.py check` 与 `npm run build` 通过。
