# Easy ERP 安卓 App（uni-app）

独立于微信小程序（`miniapp/`）的安卓内部 APK 工程。对接生产环境 API：`https://www.rysenworks.com`。

## 本地开发

```bash
cd app-android
npm install
npm run dev:app-android
```

正式签名包请用 **HBuilderX** 打开本目录后「发行 → 原生 App-云打包 → Android」。

## 打包前准备

1. 在 [DCloud 开发者中心](https://dev.dcloud.net.cn/) 创建应用，将 AppID 填入 `src/manifest.json` 根级 `appid`
2. 开通 **uniPush 2.0**，把服务端凭证配置到生产 `.env`（见仓库 `.env.example` 的 `UNIPUSH_*`）
3. Android 包名建议：`com.rysenworks.erp`（在 HBuilderX 云打包界面填写；与推送应用配置保持一致）
4. 使用自定义证书签名，妥善保管 keystore（内部分发，不上架应用市场）

## API 地址（硬约束）

`src/config.js` 中 `API_BASE_URL` **必须**为：

```text
https://www.rysenworks.com
```

请求形如 `https://www.rysenworks.com/api/...`。禁止 localhost / 内网 IP / 相对路径 `/api`。

## 登录

仅支持员工账号密码（`POST /api/auth/login/`），请求头 `X-Client: android`。

## 推送

登录成功后注册 uniPush `clientid` 到 `POST /api/notifications/push-devices/`；登出时注销。点击通知打开订单详情。

## 内部分发

1. 云打包得到 APK 后放内网盘 / 企微
2. 安装需允许「未知来源」或企业 MDM
3. 勿将签名证书与 `UNIPUSH_*` 密钥提交公开仓库

## 真机冒烟清单

1. 安装内部 APK，账号密码登录生产 `https://www.rysenworks.com`
2. 订单列表可打开；个人中心「推送状态」在注册成功后为已开启
3. 另用账号对订单留言/提及 → 安卓收到通知 → 点击进入订单详情
4. 退出登录后该设备不再收到推送
5. 确认未改动仓库内 `miniapp/` 目录
