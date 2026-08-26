---
name: Excel PDF 预览
overview: 新增独立 Gotenberg 服务，在附件上传时将 Excel/Word 转为 PDF 副本存库；订单详情预览优先用 PDF iframe，保留 SheetJS 作为无副本时的回退。
todos:
  - id: compose-gotenberg
    content: docker-compose 增加 Gotenberg 服务 + settings/GOTENBERG_URL
    status: completed
  - id: model-migration
    content: StageAttachment.preview_pdf 字段与迁移
    status: completed
  - id: gotenberg-convert
    content: gotenberg_convert.py + httpx 依赖
    status: completed
  - id: upload-delete-hook
    content: 上传转 PDF、删除清理 preview_pdf
    status: completed
  - id: api-preview-url
    content: 序列化器增加 preview_pdf_url
    status: completed
  - id: frontend-pdf-preview
    content: AttachmentFileRow 优先 PDF 预览 + StageWorkbench 传参
    status: completed
  - id: deploy-verify
    content: 迁移、compose 重建、上传复杂 Excel 验收
    status: completed
isProject: false
---

# 复杂 Excel 上传转 PDF 预览（Gotenberg）

## 目标与范围

**做：**

- 在 [`docker-compose.yml`](docker-compose.yml) 增加独立 **Gotenberg** 服务（`gotenberg/gotenberg:8`）。
- 附件上传成功时，对 **Excel（.xlsx / .xls）** 与 **Word（.docx）** 调用 Gotenberg 转 PDF，保存为副本。
- 订单详情附件区预览：有 PDF 副本时走现有 **PDF iframe**（版式、图片、水印可还原）；无副本时回退当前 SheetJS / mammoth 逻辑。
- 删除附件时同步删除 PDF 副本。

**不做：**

- 历史附件批量回填（旧文件无副本则继续回退预览或提示下载）。
- Celery/异步队列（首版上传请求内同步转换；失败不阻塞上传成功）。
- 留言区富文本内嵌文件、CSV 转 PDF、在线编辑。

## 架构

```mermaid
sequenceDiagram
  participant UI as AttachmentFileRow
  participant API as DjangoBackend
  participant Media as media_volume
  participant GB as Gotenberg

  UI->>API: POST upload attachment
  API->>Media: 保存原文件
  API->>GB: LibreOffice convert to PDF
  GB-->>API: PDF bytes
  API->>Media: 保存 preview_pdf
  API-->>UI: file_url + preview_pdf_url

  UI->>UI: 预览时优先 iframe preview_pdf_url
```

## 实现步骤

### 1. Docker Compose：Gotenberg 服务

在 [`docker-compose.yml`](docker-compose.yml) 增加：

```yaml
gotenberg:
  image: gotenberg/gotenberg:8
  container_name: erp-gotenberg
  restart: unless-stopped
  # 可选：限制内存，避免大文件拖垮主机
```

- [`backend`](docker-compose.yml) 增加 `depends_on: gotenberg`，**不**对外暴露端口（仅内网 `http://gotenberg:3000`）。
- [`.env.example`](.env.example) 增加 `GOTENBERG_URL=http://gotenberg:3000`。
- [`backend/config/settings.py`](backend/config/settings.py) 读取 `GOTENBERG_URL`（默认同上）。

### 2. 数据模型与迁移

[`backend/apps/orders/models.py`](backend/apps/orders/models.py) — `StageAttachment` 新增：

```python
preview_pdf = models.FileField(upload_to="stage_previews/%Y/%m/", blank=True, null=True)
```

新建迁移 `0007_stageattachment_preview_pdf.py`（遵循 [`backend-migration-and-model`](.cursor/skills/backend-migration-and-model/SKILL.md)）。

### 3. Gotenberg 转换服务

新建 [`backend/apps/common/gotenberg_convert.py`](backend/apps/common/gotenberg_convert.py)：

- `CONVERTIBLE_EXTENSIONS = {".xlsx", ".xls", ".docx"}`（`.csv` 不转；`.doc` 可选，LibreOffice 支持但质量参差，首版仅 docx）。
- `convert_to_pdf(file_path: str, original_name: str) -> bytes | None`：
  - `POST {GOTENBERG_URL}/forms/libreoffice/convert`
  - multipart 上传原文件，读取返回 PDF
  - 设置合理 **timeout**（如 120s）、捕获异常并打日志，失败返回 `None`（不抛到上传接口）
- 可选：单文件大小上限（如 20MB），超限跳过转换。

依赖：在 [`backend/requirements.txt`](backend/requirements.txt) 增加 `httpx`（或复用已有 HTTP 库；当前无 requests，建议 `httpx`）。

### 4. 上传与删除挂钩

[`backend/apps/orders/views.py`](backend/apps/orders/views.py) — `StageAttachmentListCreateView.post`：

1. 现有逻辑创建 `StageAttachment` 并保存原文件。
2. 若扩展名可转换且 `settings.GOTENBERG_URL` 已配置：
   - 调用 `convert_to_pdf(attachment.file.path, attachment.original_name)`
   - 成功则 `preview_pdf.save(f"{stem}.pdf", ContentFile(pdf_bytes), save=True)`
3. 转换失败：仅记录日志，**上传仍返回成功**（`preview_pdf` 为空）。

[`StageAttachmentDetailView.delete`](backend/apps/orders/views.py)：

- 删除 `preview_pdf` 文件后再删记录（与 `file` 同理）。

### 5. API 序列化

[`backend/apps/orders/serializers.py`](backend/apps/orders/serializers.py) — `StageAttachmentSerializer`：

- 新增只读字段 `preview_pdf_url`（`SerializerMethodField`，逻辑同 `file_url`）。
- `fields` 中加入 `preview_pdf_url`。

### 6. 前端预览逻辑

[`frontend/src/components/AttachmentFileRow.vue`](frontend/src/components/AttachmentFileRow.vue)：

- 新增 prop `previewPdfUrl`（可选）。
- `openPreview()` 调整：
  - 图片 / 已是 PDF → 保持现状。
  - Excel / Word：若 `previewPdfUrl` 存在 → `previewType = 'pdf'`，iframe 用 `previewPdfUrl`。
  - 否则 → 现有 `buildDocumentPreviewHtml`（SheetJS / mammoth）回退。

[`frontend/src/components/StageWorkbench.vue`](frontend/src/components/StageWorkbench.vue)（及任何使用 `AttachmentFileRow` 的地方）：

- 传入 `:preview-pdf-url="f.preview_pdf_url"`。

[`frontend/src/utils/filePreview.js`](frontend/src/utils/filePreview.js) 可保留，作为回退路径；无需删除 xlsx 依赖。

### 7. 部署与验证

1. `.env` 配置 `GOTENBERG_URL=http://gotenberg:3000`
2. `docker compose up -d --build`（含 gotenberg、backend）
3. 后端容器内执行迁移
4. 前端 `npm run build` + 重建 frontend 镜像
5. 上传图中 Order Sheet 类 `.xlsx` → 预览应显示完整 PDF（含图片与水印）
6. 上传简单 `.xlsx` 无副本场景（关闭 Gotenberg 或故意失败）→ 仍可用表格预览或提示下载

## 风险与缓解

| 风险 | 缓解 |
|------|------|
| 大 Excel 上传变慢 | 首版同步转换；日志记录耗时；后续可加异步任务 |
| Gotenberg 转换失败 | 不阻塞上传；前端回退 SheetJS |
| 内存占用 | Compose 限制 gotenberg 内存；上传大小上限 |
| 旧附件无 PDF | 回退预览；需要时可另做批量转换脚本 |
| 多页 Excel 排版 | LibreOffice 转 PDF 通常优于 SheetJS；极端宏/密码文件仍可能失败 |

## 验收标准

1. Compose 中 `erp-gotenberg` 运行，backend 可通过内网 URL 访问。
2. 新上传复杂 Excel（含插图、水印）在订单详情附件区预览为 PDF，版式与 Excel 接近。
3. 新上传 `.docx` 同样生成 PDF 预览。
4. 转换失败时上传仍成功，预览回退旧逻辑或提示不支持。
5. 删除附件后，原文件与 `stage_previews/` 下 PDF 均被清理。
6. API 响应含 `preview_pdf_url`；浏览器 Network 中预览走 PDF，不暴露 Gotenberg。

## 涉及文件

- 修改：[`docker-compose.yml`](docker-compose.yml)、[`.env.example`](.env.example)、[`backend/config/settings.py`](backend/config/settings.py)、[`backend/requirements.txt`](backend/requirements.txt)
- 新增：[`backend/apps/common/gotenberg_convert.py`](backend/apps/common/gotenberg_convert.py)、迁移 `0007_stageattachment_preview_pdf.py`
- 修改：[`backend/apps/orders/models.py`](backend/apps/orders/models.py)、[`backend/apps/orders/views.py`](backend/apps/orders/views.py)、[`backend/apps/orders/serializers.py`](backend/apps/orders/serializers.py)
- 修改：[`frontend/src/components/AttachmentFileRow.vue`](frontend/src/components/AttachmentFileRow.vue)、[`frontend/src/components/StageWorkbench.vue`](frontend/src/components/StageWorkbench.vue)
