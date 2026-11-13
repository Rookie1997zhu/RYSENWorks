---
name: 订单图片区 OSS 签名 URL 过期修复方案
overview: ""
todos: []
isProject: false
---

---
todos:
  - id: "fix-upload-stable-url"
    content: "修改 _save_rich_upload：返回 MEDIA_URL 稳定路径，禁止嵌入 default_storage.url() 签名链"
    status: completed
  - id: "add-normalize-resign-helpers"
    content: "新增 normalizeRichMediaHtml / resignRichMediaHtml / resignMediaSrc 工具"
    status: completed
  - id: "wire-serializers"
    content: "写路径校验 normalize；Order/Comment/封面读路径 resign"
    status: completed
  - id: "backfill-command"
    content: "management command 回填 image_html 与留言 content 中的过期签名 URL"
    status: completed
  - id: "tests-and-verify"
    content: "补单测；重启 backend；回填后验证 RY-DL-HM-26-176 与新上传"
    status: completed
isProject: true
---
# 订单图片区 OSS 签名 URL 过期修复方案

## 目标与范围

**目标**：图片区上传后，任意用户在任意时间打开订单都能正常看到图；封面同理。留言富文本若插入了同一套 `rich-media`/`rich-file` 链接，一并修好。

**做**：
- 上传接口不再返回 OSS signed URL
- 入库 HTML 只保留稳定媒体路径
- 详情/列表/留言读出时按需重签
- 回填已写入签名链的历史数据（至少订单 33–36，及同类留言）

**不做**：
- 不改阶段附件下载/预览链路（已有现签）
- 不把桶改成公共读、不靠把 `OSS_SIGNED_URL_EXPIRES` 调到极大
- 不改前端编辑器 UI；前端可继续用接口返回的 URL

## 根因（已核实）

[`_save_rich_upload`](backend/apps/orders/views.py) 在 OSS 模式下调用 `default_storage.url()`，得到约 1 小时过期的签名链，经 Quill 写入 `image_html` 永久落库。本地 `/media/rich_files/...` 无文件（404），过期后他人无缓存即裂图。旧单仍是稳定 `/media/...`，故正常。

```mermaid
flowchart LR
  upload[rich-media上传] --> bad[返回OSS签名URL]
  bad --> save[写入image_html]
  save --> expire[1小时后Expires失效]
  expire --> others[他人打开裂图]
```

## 目标数据流

```mermaid
flowchart LR
  upload[rich-media上传] --> stable["返回 https://站点/media/rich_files/..."]
  stable --> db[DB存稳定路径]
  db --> ser[Serializer读出]
  ser --> sign[OSS则重签临时URL]
  sign --> ui[前端v-html / 封面]
```

## 实现步骤

### 1. 上传：返回稳定站点路径

改 [`backend/apps/orders/views.py`](backend/apps/orders/views.py) 的 `_save_rich_upload`：

- `default_storage.save(...)` 仍写 OSS/本地
- **禁止**再用 `default_storage.url(path)` 作为嵌入 URL
- 返回 `request.build_absolute_uri(settings.MEDIA_URL + path)`，形态与历史正常订单一致：`https://www.rysenworks.com/media/rich_files/{order_id}/{uuid}.ext`

### 2. 公共工具：规范化入库 + 读出重签

在 [`backend/apps/orders/cover_image.py`](backend/apps/orders/cover_image.py)（或新建 `rich_media_urls.py`）增加：

- `normalizeRichMediaHtml(html)`（写路径）
  - 将 `*.aliyuncs.com/.../rich_files/...`（含 query）还原为 `/media/rich_files/...`
  - 将带 `?OSSAccessKeyId=` / `Signature=` 的同站 `/media/rich_files/...` 去掉 query
  - 去掉编辑态残留 `is-resizable-selected`
  - 解码 HTML 实体后再处理，避免 `&amp;` 残留进封面提取
- `resignRichMediaHtml(html, request)`（读路径）
  - 对 `/media/rich_files/...`（及同站绝对路径）在 OSS 开启时替换为 `storage.generateSignedUrl(object_name)`
  - 非 OSS 时仅 `absolutizeMediaUrl`
- `resignMediaSrc(src, request)`：封面单 URL 复用同一逻辑

### 3. 写路径：校验时规范化

[`backend/apps/orders/serializers.py`](backend/apps/orders/serializers.py)：

- `OrderImageContentSerializer.validate_image_html`：`sanitize_html` 后接 `normalizeRichMediaHtml`
- `StageCommentSerializer.validate_content`：同样规范化（留言也走同一上传）

### 4. 读路径：序列化时重签

同文件：

- `OrderSerializer`：输出 `image_html` 时对 DB 原文做 `resignRichMediaHtml`（可用 `SerializerMethodField` 或 `to_representation`）
- `OrderListSerializer.get_cover_image_url`：从**原文**抽 src → `normalize`/`resignMediaSrc`，保证封面不是过期链、也不含字面量 `&amp;`
- `StageCommentSerializer`：输出 `content` 时重签（列表/创建响应一致）
- 翻译接口若直接回 `comment.content` / `translated_html`，对含图的原文展示路径一并重签（翻译结果一般无图 URL，按现有代码点检查即可）

### 5. 历史数据回填

新增 management command（例如 `normalize_rich_media_html`）：

- 扫描 `orders_order.image_html`、`orders_stagecomment.content`（表名以模型为准）
- 凡含 `aliyuncs.com` + `rich_files` 或 `OSSAccessKeyId` 的记录，写回 `normalizeRichMediaHtml` 结果
- 支持 `--dry-run`；上线先 dry-run 再执行

已知需修：订单 id 33–36（含 `RY-DL-HM-26-176`）。

### 6. 测试

扩展 [`backend/apps/orders/tests_cover_image.py`](backend/apps/orders/tests_cover_image.py) 或新增用例：

- `_save_rich_upload`（可 mock storage）返回值不含 `OSSAccessKeyId`
- `normalize` 能剥掉签名 query 并得到 `/media/rich_files/...`
- `resign` 在 mock OSS 下把稳定路径换成带 Signature 的 URL
- `get_cover_image_url` 对已过期签名 HTML 仍能产出可用新链（基于 object key，不依赖旧 Expires）

### 7. 部署与验证

- 改后端 → `docker compose restart backend`（按 [`docker-deploy`](.cursor/skills/docker-deploy/SKILL.md)）
- 跑回填命令
- 人工：打开 `RY-DL-HM-26-176` 图片区与封面；新上传一张图后换账号/无缓存打开；留言插图同测

## 风险与缓解

| 风险 | 缓解 |
|------|------|
| 仅改上传不回填，旧单仍裂图 | 必须跑 normalize 命令 |
| 前端仍把临时签名写回保存 | 写路径 `normalize` 兜底 |
| 列表 100 条封面每次重签 | 仅本地 HMAC/SDK 签 URL，无 OSS HTTP；可接受 |
| Caddy `/media/rich_files` 在 OSS 模式下仍是 404 | 前端只应使用 API 重签后的 HTML/封面；勿依赖裸 `/media` 直链 |
| 误伤非 rich_files 外链图 | 规范化/重签白名单限定 `rich_files/` 与已知 OSS bucket host |

## 验收标准

1. 新上传 `POST .../rich-media/` 返回的 `url` **不含** `OSSAccessKeyId`/`Signature`/`Expires`，且为站点 `/media/rich_files/...`。
2. 保存后 DB 中 `image_html` 的 img src 为稳定路径（无签名参数）。
3. `GET /api/orders/{id}/` 的 `image_html` 在 OSS 模式下为**新**签名 URL，curl 可 200 拉到图片。
4. 列表 `cover_image_url` 同样可访问，且无字面量 `&amp;`。
5. 订单 `RY-DL-HM-26-176` 回填后，无缓存浏览器打开图片区可见图。
6. 签名故意过期后（或等 1h）再 GET 详情，返回的是新 Expires，仍可见（证明读时重签）。
7. 现有无图订单、旧 `/media/...` 订单行为不变。

## 建议的下一步

确认本方案后进入 `feature-implementation` 按步骤改后端 + 回填 + 自检；前端原则上零改动。