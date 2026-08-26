# Easy ERP 微信小程序（uni-app）

第一版：微信登录绑定员工账号、订单列表、订单详情阶段留言。

## 本地开发

```bash
cd miniapp
npm install
npm run dev:mp-weixin
```

用微信开发者工具打开目录 `miniapp/dist/dev/mp-weixin`。

API 默认指向 `https://www.rysenworks.com`（见 `src/config.js`）。

## 正式发布前提

1. 微信公众平台 → 开发管理 → 开发设置 → 服务器域名，配置 request 合法域名为 `https://www.rysenworks.com`
2. 后端 `.env` 配置 `WECHAT_MINI_APPID` / `WECHAT_MINI_SECRET`（Secret 勿提交仓库）
3. 服务器 `.env` 设置 `ERP_SITE_ADDRESS=www.rysenworks.com`，并按仓库 `Caddyfile` / `docker-compose` 暴露 443

## AppID

`wxa60282fe64f78448`（已写入 `src/manifest.json`）
