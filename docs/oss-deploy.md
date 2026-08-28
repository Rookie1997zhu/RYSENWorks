# OSS 对接部署说明（仅云服务器）

> 旧附件迁移命令 **只在云服务器** 执行，不要在本地开发机跑。
>
> 本地开发机的 `.env` 保持 `OSS_ACCESS_KEY_ID` / `OSS_ACCESS_KEY_SECRET` / `OSS_BUCKET` 为空，附件走容器内磁盘，不连线上桶。

## 1. 更新服务器 `.env`

将本地 `.env.production` 中的 `OSS_*` 段同步到服务器项目根目录的 `.env`。

必需项：

```env
OSS_ACCESS_KEY_ID=...
OSS_ACCESS_KEY_SECRET=...
OSS_BUCKET=rysenworks-erp-media
OSS_ENDPOINT=oss-cn-hongkong.aliyuncs.com
OSS_REGION=cn-hongkong
OSS_SIGNED_URL_EXPIRES=3600
OSS_USE_ACCELERATE=0
```

## 2. 重建 backend 与 worker

```bash
cd ~/easy-ERP   # 以服务器实际目录为准
docker compose up -d --build backend worker
docker compose ps
docker compose logs backend --tail 40
```

## 3. 迁移旧附件到 OSS（仅服务器、上线后）

确认新上传已能进桶之后，再迁移历史文件：

```bash
docker compose exec backend python manage.py migrate_media_to_oss --dry-run
docker compose exec backend python manage.py migrate_media_to_oss
```

## 4. 安全提醒

AccessKey 曾写在工作区 `api key.md`。若文件曾外传，请到阿里云 RAM **轮换/禁用旧 Key** 并更新服务器 `.env`。

## 5. 预览与下载的链路差异

阿里云 **OSS 默认域名**（`*.aliyuncs.com`）会对部分文件强制返回 `Content-Disposition: attachment` 与 `x-oss-force-download: true`，浏览器因此无法在 iframe 内联预览（表现为白屏）。因此当前实现：

- **下载**：鉴权后 302 到 OSS 签名 URL，直连香港桶。
- **预览**：由后端从 OSS 读取后同域流式输出（`Content-Disposition: inline`），不走 302。

若后续为桶绑定自定义域名，可让预览也改为 302 直连（本次未实施）。

## 6. 验收

- 新上传文件出现在香港桶 `rysenworks-erp-media`
- 点「下载」时 Network 中出现对 `*.aliyuncs.com` 的请求（302 之后）
- 点「预览」PDF 能在弹窗 iframe 中显示，响应来自 `/api/orders/.../content/?purpose=preview`
- 无权限仍 401/403
