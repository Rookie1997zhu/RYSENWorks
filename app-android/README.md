# RYSENWorks 安卓 App（uni-app）

独立于微信小程序（`miniapp/`）的安卓内部 APK 工程。对接生产环境 API：`https://www.rysenworks.com`。

基线提交：`fe74b9ab`（含账号密码登录、`X-Client: android`、uniPush 设备注册）。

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
3. Android 包名：`com.rysenworks.erp`
4. 使用自定义证书签名（内部分发）

## API 地址（硬约束）

`src/config.js` 中 `API_BASE_URL` **必须**为 `https://www.rysenworks.com`。  
请求形如 `https://www.rysenworks.com/api/...`。

## 功能地图（16 页）

| 页面 | 路径 | 说明 |
|---|---|---|
| 登录 | `pages/login` | 账号密码；非 Tab |
| 订单 | `pages/orders` | Tab；列表/筛选 |
| 订单详情 | `pages/order-detail` | 概览/协作/资料 |
| 订单表单 | `pages/order-form` | 新建/编辑 |
| 排产 | `pages/schedule` | Tab |
| 库存 | `pages/inventory` | Tab |
| 库存详情/表单 | `inventory-detail` / `inventory-form` | |
| 来料 | `pages/arrivals` | Tab（短名「来料」） |
| BOM 列表/详情 | `bom-list` / `bom-detail` | |
| 审批列表/表单/详情 | `approvals` 等 | 从「我的」进入 |
| 通知 | `pages/notifications` | |
| 我的 | `pages/profile` | Tab；语言/推送/审批入口 |

客户角色：服务端限制订单范围；库存/来料/审批按现有权限隐藏。

## 阶段 1 验收路径

1. 登录（RYSENWorks 品牌）→ 订单列表  
2. 搜索/筛选 → 进入详情三分区（概览 / 协作 / 资料）  
3. 协作留言；有权限时选文件上传附件  
4. 返回列表：关键词、筛选、分页与滚动位置保留  

## 推送

登录成功后注册 uniPush `clientid`；登出注销。点击通知打开订单详情。

## 真机冒烟清单

1. 安装内部 APK，账号密码登录生产  
2. 走完阶段 1 验收路径  
3. 推送：留言/提及 → 安卓收到 → 进详情  
4. 确认未改动 `miniapp/`  

## 阶段 2 验收路径（开发冒烟）

1. 来料：按订单/明细切换、「仅最近变化」两模式均带 `changed`、导入全屏预览确认  
2. 排产：默认周议程，跨月周边界可见订单；可切月历；假日/休假展示  
3. 库存：列表「名→编号→数量→货架→供应商」；详情概况/流水/资料；调整后才改本地数量  
4. 消息：全部/未读/提到我/回复筛选；全部已读有反馈  
5. 审批：员工仅「我的」；管理员/采购可见 todo/all；采购仅能决定 `supply_purchase`  
6. 我的：工作/设置分组；提醒状态可重试/去设置；退出解绑并清缓存  
7. 推送：未登录点推送 → 登录后回订单；热点击不重复压栈  

分支建议：`feat/android-phase-2`（承接阶段 0+1）。

## 阶段 3 · 设备与业务回归

本阶段以**真机回归 + 阻断修复 + 记录归档**为主，不做扫码/离线/新推送事件/平板双栏等「本轮之后」能力。

### 记录与结论

- 可复核矩阵：[`docs/PHASE3_DEVICE_REGRESSION.md`](docs/PHASE3_DEVICE_REGRESSION.md)（用例 ID 对齐设计案 check-1～18）
- **当前结论：未整体通过。** 矩阵与本地 `client=android` 已齐；真机阻断级仍多「无法验证」。
- **W0/W1（同步排期）：** 订单表单加深（终端客户/要求/改交期原因/封面）、来料交货增减、库存流水删除已合入；详见 `docs/PHASE3_DEVICE_REGRESSION.md` W1 抽测表。
- **W2 工作台：** 「我的」入口 → `pages/workbench`（必看交期/待办/快捷/近 7 日排产）；客户无入口；不新增 Tab。
- **W4 客户只读：** 「我的」→ 客户列表/详情（含最终客户）；无创建编辑删除；客户角色无入口。
- 已知限制：
  - AppID 已填 `__UNI__5D55A0E`；仍须开通 uniPush 2.0 并真机验推送
  - 生产 `www.rysenworks.com` 需部署含 android 统计的后端提交后，E-03 现网才算通过
  - 生产写操作（来料增减、流水删除、改交期）须用可控测试单

### 打包注意

1. API 仍为生产：`https://www.rysenworks.com`
2. 包名：`com.rysenworks.erp`；版本以云打包填写为准（工程默认 `1.0.0` / `100`）
3. 安装后按矩阵 A→E 勾选；P0/P1 只修 `app-android/`（统计枚举除外）
4. 统计：App 上报 `client=android`；后端需已部署含 `BehaviorEvent.Client.ANDROID` 的版本，控制台按 client 维度与 miniapp 分列

### 通过标准（回填矩阵后）

阻断级全部通过；体验级无 P0/P1；剩余仅为已记录 P2/延期项；`miniapp/` 无改动。

## V3 阶段 A · 视觉底座与组件样板

柔和商务工具风 tokens + 共享组件语义对齐；样板挂载订单列表/详情外壳（不重做信息架构）。

- 说明与验收备注：[`docs/V3_PHASE_A.md`](docs/V3_PHASE_A.md)
- tokens：`src/styles/tokens.scss`（同步 `uni.scss`）
- 组件：`AppButton`（primary/secondary/text/danger）、`Field`、`SectionHeader`、`BusinessEntry`、`BusinessRow`
- 样板：`pages/orders`、`pages/order-detail`（及 `OrderOverview` / `StageActions`）

## V3 阶段 B · 订单列表 IA + 详情概览

- 说明与验收：[`docs/V3_PHASE_B.md`](docs/V3_PHASE_B.md)
- 列表：搜索+筛选、分段+结果/清除、`OrderListItem` 名称优先
- 概览：来料摘要、最多四入口、流程折叠；日报/质检挂概览 Panel

## V3 阶段 C · 高频业务换皮

- 说明与验收：[`docs/V3_PHASE_C.md`](docs/V3_PHASE_C.md)
- 来料 / 库存套件 / 审批套件：tokens + `AppButton`/`Field`/`SearchField` 等

## V3 阶段 D · 业务完整覆盖换皮

- 说明与验收：[`docs/V3_PHASE_D.md`](docs/V3_PHASE_D.md)
- 排产 / BOM / 消息 / 我的+工作台 / 订单表单+CustomerPicker / 登录轻量
- **阶段 E 起：** 真机 dp、窄屏、韩文、安全区与异步返回验收
