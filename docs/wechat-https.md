# 微信小程序正式环境：域名与 HTTPS

当前公网 IP：`47.80.243.26`。微信正式版 **不接受纯 IP、不接受 HTTP**，发布前需完成：

## 1. 域名解析

将业务域名（例如 `erp.example.com`）A 记录指向 `47.80.243.26`。

## 2. 服务器环境变量

在服务器 `.env` 中增加：

```env
ERP_SITE_ADDRESS=erp.example.com
ALLOWED_HOSTS=erp.example.com,47.80.243.26,localhost
WECHAT_MINI_APPID=wxa60282fe64f78448
WECHAT_MINI_SECRET=<在微信公众平台重置后的 Secret>
```

然后重启 Caddy / Compose：

```bash
docker compose up -d caddy
```

Caddy 会对 `ERP_SITE_ADDRESS` 自动申请 Let's Encrypt 证书（需 80 可被公网访问）。

## 3. 微信公众平台

登录 [微信公众平台](https://mp.weixin.qq.com/) → 开发管理 → 开发设置 → 服务器域名：

- request 合法域名：`https://erp.example.com`（不要带路径，不要用 IP）
- 第一版不做上传，uploadFile / downloadFile 可暂不填

开发版可在开发者工具勾选「不校验合法域名」，继续用 `http://47.80.243.26`。

## 4. 小程序 API 地址

将 [`miniapp/src/config.js`](../miniapp/src/config.js) 中 `API_BASE_URL` 改为：

```js
export const API_BASE_URL = 'https://erp.example.com'
```

重新 `npm run build:mp-weixin` 后上传体验版。
