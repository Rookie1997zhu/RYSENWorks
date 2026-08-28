# CDN（ESA）与 OSS 配置方法

面向本项目当前架构：`www.rysenworks.com` 走阿里云 ESA；附件存香港 OSS 私有桶。本地开发不连 OSS。

---

## 角色分工

| 组件 | 用途 | 本项目现状 |
|------|------|------------|
| **ESA（边缘安全加速）** | 加速/防护 **网站**（HTML/API/静态页） | 已用：`www` CNAME 接入 ESA |
| **OSS** | 存附件、预览 PDF、富文本图等 | 香港桶 `rysenworks-erp-media`，私有读 |
| **files 专用 CDN / 第二套 ESA** | 给附件域名再套一层加速 | **未做**（省费用；下载直连 OSS 外网） |

上传仍经 ERP API 写入 OSS；下载鉴权后 302 到 OSS 签名 URL；预览因默认域名强制下载，由 API 同域流式输出。

---

## 一、网站 CDN / ESA（www）

### 1. 目标

浏览器访问 `https://www.rysenworks.com` → ESA → 源站 ECS（Caddy:80/443）。

### 2. 控制台大致步骤

1. 阿里云 **ESA** 添加站点（按控制台指引选 CNAME 接入，不要改成整站 NS，除非你已确认 Gabia 可切 NS）。
2. 在域名注册商（Gabia 等）为 `www` 添加 ESA 要求的 **CNAME**（值以控制台为准）。
3. 若控制台要求 TXT 所有权验证，按页面填写（与下方 OSS 的 `_dnsauth` 是两套验证，勿混用）。
4. 源站填 ECS 公网 IP（如 `47.80.243.26`），协议 HTTP/HTTPS 与回源端口与 Caddy 一致。
5. 服务器 `.env`：

```env
ERP_SITE_ADDRESS=www.rysenworks.com
ALLOWED_HOSTS=rysenworks.com,www.rysenworks.com,47.80.243.26,localhost,127.0.0.1
CORS_ALLOWED_ORIGINS=https://rysenworks.com,https://www.rysenworks.com
```

6. 重启 Caddy：`docker compose up -d caddy`（证书可由 Caddy 或 ESA 侧策略决定，以现网为准）。

### 3. 验收

- 浏览器打开 `https://www.rysenworks.com` 可登录。
- 小程序正式版 request 合法域名填 `https://www.rysenworks.com`（详见 [wechat-https.md](wechat-https.md)）。

---

## 二、OSS（附件存储）

### 1. 创建桶

| 项 | 建议值 |
|----|--------|
| Bucket | `rysenworks-erp-media`（全局唯一，已用则保持） |
| 地域 | **中国香港** `cn-hongkong` |
| 读写权限 | **私有** |
| 存储类型 | 标准 |

Endpoint 示例：`oss-cn-hongkong.aliyuncs.com`。

### 2. RAM AccessKey

1. RAM 建子用户（如 `erp-oss`），开通 OpenAPI。
2. 创建 AccessKey，只保存在服务器 `.env` / 本地 `.env.production`（均已 gitignore）。
3. 授权对该 Bucket 的读写（最小权限，避免主账号全开）。

### 3. CORS（控制台）

桶 → 权限管理 → 跨域设置，至少允许站点 Origin，例如：

- 来源：`https://www.rysenworks.com`、`http://localhost`（仅开发需要时）
- 方法：`GET`、`HEAD`、`PUT`、`POST`（按实际上传是否直传调整；当前上传走 API 时重点保证 GET/HEAD）
- 允许 Headers：`*`
- 暴露 Headers：`ETag`、`Content-Disposition`
- 勾选 **Vary: Origin**（若控制台有该项）

### 4. 服务器环境变量

同步到**云服务器**项目根 `.env`（不要写进 Git）：

```env
OSS_ACCESS_KEY_ID=...
OSS_ACCESS_KEY_SECRET=...
OSS_BUCKET=rysenworks-erp-media
OSS_ENDPOINT=oss-cn-hongkong.aliyuncs.com
OSS_REGION=cn-hongkong
OSS_SIGNED_URL_EXPIRES=3600
OSS_USE_ACCELERATE=0
```

本地 `.env` 保持 `OSS_ACCESS_KEY_ID` / `OSS_ACCESS_KEY_SECRET` / `OSS_BUCKET` **为空**，继续用磁盘。

### 5. 部署与迁移

见 [oss-deploy.md](oss-deploy.md)：

```bash
docker compose up -d --build backend worker
# 仅服务器、上线后：
docker compose exec backend python manage.py migrate_media_to_oss --dry-run
docker compose exec backend python manage.py migrate_media_to_oss
```

### 6. 预览 vs 下载（默认域名限制）

OSS **默认域名**（`*.aliyuncs.com`）常强制 `Content-Disposition: attachment`，iframe PDF 会白屏。当前代码策略：

- **下载**：302 → OSS 签名 URL（`attachment`）
- **预览**：ERP 同域流式（`inline`），不 302

---

## 三、OSS 自定义域名（可选，用于预览直链）

若希望预览也直连 OSS、不再经 ECS 拉流，需为桶绑定**子域名**（不要占用 `www`）。

### 1. 选域名

推荐：`oss.rysenworks.com` 或 `media.rysenworks.com`。

### 2. TXT 所有权验证（阿里云弹窗）

记录类型：**TXT**。主机记录按绑定对象填写：

| 绑定域名 | 主机记录 |
|----------|----------|
| `oss.rysenworks.com` | `_dnsauth.oss` |
| `media.rysenworks.com` | `_dnsauth.media` |
| `rysenworks.com`（不推荐） | `_dnsauth` |

记录值用控制台给出的字符串；其它参数默认。

### 3. CNAME

验证通过后增加：

| 主机记录 | 类型 | 记录值（示例） |
|----------|------|----------------|
| `oss` | CNAME | `rysenworks-erp-media.oss-cn-hongkong.aliyuncs.com` |

### 4. HTTPS 证书

在 OSS 控制台为自定义域名配置证书（或按阿里云指引托管），浏览器预览需 HTTPS。

### 5. 代码侧

绑定并解析生效后，需在 ERP 配置签名 URL 使用自定义域名（当前未接 `OSS_CUSTOM_DOMAIN`；接好前仍按「预览走 API」）。接好后可再改 content 视图，让 `inline` 也 302。

---

## 四、不建议做的事

- 用 `www` 同时当网站 ESA 源和 OSS 自定义域名（冲突、难排查）。
- 本地填满 `OSS_*` 连生产桶（污染线上数据；本仓库约定本地留空）。
- 桶设为公共读（签名与权限校验失去意义）。
- 把 AccessKey 提交到 Git / 贴到公开聊天。

---

## 五、快速对照清单

**网站 ESA**

- [ ] `www` CNAME → ESA
- [ ] 源站 ECS + `ERP_SITE_ADDRESS=www.rysenworks.com`
- [ ] HTTPS 可访问，小程序合法域名已配

**OSS**

- [ ] 香港私有桶 + RAM Key + CORS
- [ ] 服务器 `.env` 四项齐全并重建 backend/worker
- [ ] 新上传进桶；下载 302 到 `*.aliyuncs.com`
- [ ] 预览 PDF 同源 iframe 正常（不依赖自定义域名）

**可选自定义域名**

- [ ] TXT `_dnsauth.<子域>` 验证通过
- [ ] CNAME 子域 → 桶外网域名
- [ ] HTTPS 证书生效
- [ ]（后续）ERP 签名改用自定义域名并打开预览 302
