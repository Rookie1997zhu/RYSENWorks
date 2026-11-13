# WorkBuddy ↔ ERP Bot 对接说明（一期）

## 概览

- ERP 为业务用户创建独立 **Bot 账号**，订单数据范围跟随绑定用户。
- 阶段文件查看/上传权限在个人主页单独勾选。
- `@提及`：ERP 写站内通知后，向配置的 HTTPS Webhook 实时 POST。
- **日报**：由 WorkBuddy 定时调用 ERP `GET /api/bot/daily-summary/`，再推送到微信等通道。

## 1. 在 ERP 创建 Bot

1. 非客户角色登录 → **个人主页** → **WorkBuddy Bot** → **创建 Bot**。
2. 立即复制明文 `API Token`（仅显示一次）；丢失则「重置 Token」。
3. 可选配置：
   - 通知 Webhook（必须 `https://`，禁止 localhost）
   - `@提及实时推送` / `允许日报接口` / `启用 Bot`
   - 各阶段文件查看、上传勾选

## 2. Token 鉴权

请求头：

```http
Authorization: Bearer erpbot_<token>
```

- 前缀必须为 `erpbot_`。
- 停用绑定、错误 Token → 401/403。
- Bot 账号**禁止**用户名密码登录前台。

## 3. 日报接口（WorkBuddy 定时）

```http
GET /api/bot/daily-summary/
Authorization: Bearer erpbot_<token>
```

返回要点：`as_of`、`owner_username`、`summary`、`stage_backlog`、`delivery`、`milestone`（结构与工作台 attention 同类汇总）。

WorkBuddy 侧建议：

1. 新建定时任务（例如每天 09:00）。
2. 用 HTTP Skill / 自定义连接器带 Token 调用上述 URL。
3. 将 JSON 渲染为短文本后推送到已绑定的微信等通道。
4. 保持 WorkBuddy 客户端或云端定时在线；ERP 一期不自建日报 cron。

## 4. @提及 Webhook 载荷示例

ERP 在创建 mention 通知成功后异步 POST（失败只记日志，不阻断留言）：

```json
{
  "event": "mention",
  "notification_id": 123,
  "order_id": 45,
  "order_no": "RY-001",
  "stage": "purchase",
  "summary": "张三 在订单 RY-001 的留言中提到了你",
  "actor_username": "zhangsan",
  "comment_id": 78,
  "recipient_username": "lisi"
}
```

可将 Webhook 指向 WorkBuddy 可接收的 HTTPS 入口，或企业微信机器人 URL（需自行适配字段）。

## 5. 常用业务 API（Bot Token）

与人工账号相同资源路径，例如：

- `GET /api/orders/`、`GET /api/orders/{id}/`
- 阶段文件：受 Bot 勾选的 `stage_file_view` / `stage_upload` 约束
- 订单可见范围 = **绑定用户** 可见范围

高危能力（删单、改权限等）仍按现有权限码拒绝；一期不要把 Bot 当管理员。

## 6. 排错

| 现象 | 排查 |
|------|------|
| 401 | Token 错误、已重置、绑定停用 |
| 403 日报 | 未开「允许日报」或非 Bot Token |
| 无 @ 推送 | 未开提及开关、Webhook 空/非 https、RQ 未跑时看同步失败日志 |
| 看不到某阶段文件 | 未勾选对应查看/上传阶段 |
