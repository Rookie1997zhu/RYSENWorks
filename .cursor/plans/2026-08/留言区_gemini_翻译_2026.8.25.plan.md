---
name: 留言区 Gemini 翻译
overview: PC 留言区「翻译」已落地；补充微信小程序订单详情留言板同步接入同一 Gemini 翻译接口（按当前界面语言译 HTML，译文展开在原文下，不落库）。
todos:
  - id: backend-gemini-config
    content: requirements + settings + gemini_translate.py 翻译服务
    status: completed
  - id: backend-translate-api
    content: CommentTranslateView 接口与路由注册
    status: completed
  - id: frontend-translate-ui
    content: StageWorkbench 翻译按钮/状态/API 调用
    status: completed
  - id: i18n-deploy-verify
    content: 中韩 i18n 文案 + .env.example + 部署验收
    status: completed
  - id: miniapp-translate-ui
    content: 小程序 order-detail 翻译按钮/状态 + commentTranslateApi + i18n
    status: pending
isProject: false
---

# 留言区 AI 翻译（Gemini）

## 目标与范围

**做：**

- 在 [`StageWorkbench.vue`](frontend/src/components/StageWorkbench.vue) 留言区，每条留言标题行增加 **「翻译」** 按钮。
- 点击后调用后端 Gemini 接口，将留言 **富文本 HTML** 译为 **当前界面语言**（`zh-CN` → 简体中文，`ko-KR` → 韩文）。
- 译文以只读块展示在原文下方；再次点击可收起（toggle）。
- API Key 经 **后端环境变量** 注入，**不在前端暴露**；本地将 [`api key.md`](api key.md) 中的密钥写入项目根 [`.env`](.env) 的 `GEMINI_API_KEY`（[`.env.example`](.env.example) 补充占位说明）。

**补充（小程序，待做）：**

- 在 [`miniapp/src/pages/order-detail/index.vue`](miniapp/src/pages/order-detail/index.vue) 统一留言板每条留言旁增加「翻译」按钮，行为对齐 PC。
- 复用已有后端 `POST /api/orders/{order_id}/comments/{comment_id}/translate/`，**不改后端**。
- `target_lang` 取小程序当前 `locale`（`zh-CN` / `ko-KR`）；译文用 `rich-text` 展示在原文下方，可收起。
- [`miniapp/src/api/index.js`](miniapp/src/api/index.js) 增加 `commentTranslateApi`；[`miniapp/src/i18n`](miniapp/src/i18n) 补 `order.translate` / `translating` / `translationLabel` / `translationFailed` 等 key。

**不做：**

- 译文持久化入库、评论编辑。
- 图片 OCR、附件内容翻译（仅翻译 HTML 内可见文字；保留 `<img>` / `<a href>` 原样）。
- 批量翻译、自动翻译。

## 架构

```mermaid
sequenceDiagram
  participant UI as StageWorkbench
  participant API as DjangoBackend
  participant Gemini as GeminiAPI

  UI->>API: POST .../comments/{id}/translate/ { target_lang }
  API->>API: 校验订单与留言归属 + sanitize
  API->>Gemini: generateContent(HTML + prompt)
  Gemini-->>API: translated HTML
  API->>API: sanitize_html
  API-->>UI: { translated_html }
  UI->>UI: 原文下方展示译文
```

## 实现步骤

### 1. 配置与依赖

| 项 | 说明 |
|----|------|
| [`backend/requirements.txt`](backend/requirements.txt) | 新增 `google-generativeai>=0.8` |
| [`backend/config/settings.py`](backend/config/settings.py) | `GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")`；`GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")` |
| [`.env.example`](.env.example) | 增加 `GEMINI_API_KEY=`、`GEMINI_MODEL=gemini-2.0-flash` 注释 |
| 本地 `.env` | 手动填入 `api key.md` 中的密钥（**勿提交**；建议将 `api key.md` 加入 [`.gitignore`](.gitignore)） |

Docker 已通过 `env_file: .env` 注入 backend，改 `.env` 后 `docker compose up -d --build backend` 即可。

### 2. 后端：Gemini 翻译服务

新建 [`backend/apps/common/gemini_translate.py`](backend/apps/common/gemini_translate.py)：

- `translate_html(html: str, target_lang: str) -> str`
- `target_lang` 映射：`zh-CN` → `Simplified Chinese`，`ko-KR` → `Korean`
- Prompt 要点：只译可见文字；**保留 HTML 标签、属性、`src`/`href` URL**；禁止 markdown 代码块包裹；无 API Key 时抛明确异常
- 调用 `google.generativeai.GenerativeModel(GEMINI_MODEL).generate_content(...)`；超时与异常统一包装

输出经现有 [`sanitize_html`](backend/apps/common/html_sanitize.py) 消毒后再返回。

### 3. 后端：翻译接口

在 [`backend/apps/orders/views.py`](backend/apps/orders/views.py) 新增 `CommentTranslateView`（`IsAuthenticated`）：

- 路由（[`backend/apps/orders/urls.py`](backend/apps/orders/urls.py)）：
  `POST /api/orders/<order_id>/comments/<comment_id>/translate/`
- 请求体：`{ "target_lang": "zh-CN" | "ko-KR" }`（前端传当前 `locale`）
- 校验：留言 `comment.order_id == order_id`；`target_lang` 枚举合法
- 未配置 Key → `503` + `GEMINI_NOT_CONFIGURED`
- Gemini 失败 → `502` + `GEMINI_TRANSLATE_FAILED`
- 成功 → 标准 `ok` 包，`data: { translated_html }`

### 4. 前端：API 与 UI

**API** — [`frontend/src/api/index.js`](frontend/src/api/index.js)：

```javascript
export function commentTranslateApi(orderId, commentId, targetLang) {
  return http.post(`/orders/${orderId}/comments/${commentId}/translate/`, {
    target_lang: targetLang,
  })
}
```

**UI** — [`StageWorkbench.vue`](frontend/src/components/StageWorkbench.vue)：

- `comment-head` 右侧增加 `el-button` link 型「翻译」
- 状态：`translationMap`（`commentId → { html, visible, loading }`）
- 点击逻辑：
  - 已有译文且 `visible` → 收起
  - 已有译文未展示 → 直接展开
  - 无译文 → `loading` + 调 API，`locale` 取自 `useI18n().locale`
- 原文下方条件渲染：

```html
<div v-if="translationMap[item.id]?.visible" class="comment-translation">
  <span class="translation-label">{{ t('order.translationLabel') }}</span>
  <div class="rich-readonly" v-html="translationMap[item.id].html" />
</div>
```

- 样式：译文区浅蓝左边框 / 略小字号，与原文区分

**i18n** — [`zh-CN.js`](frontend/src/i18n/zh-CN.js) / [`ko-KR.js`](frontend/src/i18n/ko-KR.js)：

- `order.translate`：翻译
- `order.translating`：翻译中…
- `order.translationLabel`：译文
- `order.translationFailed`：翻译失败，请稍后重试
- `order.translationNotConfigured`：翻译服务未配置（可选，映射后端错误码）

### 5. 部署验证

1. `.env` 写入 `GEMINI_API_KEY`
2. `docker compose up -d --build backend frontend`（或本地 backend 重启 + 前端 `npm run build`）
3. Ctrl+F5 → 订单详情留言区 → 点「翻译」→ 译文出现在原文下方
4. 切换界面语言（中/韩）后分别验证目标语言正确

## 风险与缓解

| 风险 | 缓解 |
|------|------|
| API Key 泄露 | 仅后端 `.env`；不写入前端；`api key.md` 建议加入 gitignore |
| XSS | Gemini 输出再走 `sanitize_html` |
| 富文本结构破坏 | Prompt 明确要求保留标签与 URL；失败时前端只展示错误提示 |
| 费用/限流 | 按需点击、单条翻译；可选后续加 Redis 缓存（本版不做） |
| 已为目标语言 | 仍调用 Gemini（可能返回近似原文）；可接受 |

## 验收标准

1. 每条留言旁可见「翻译」按钮；loading 态正常。
2. 中文界面下点击，韩文留言译为简体中文；韩文界面下译为韩文。
3. 含图片、文件链接的留言：图片/链接仍可用，仅文字被翻译。
4. 再次点击可收起译文；切换订单/阶段后状态不串台（按 `commentId` 隔离）。
5. 未配置 `GEMINI_API_KEY` 时有明确错误提示，不白屏。
6. API Key 不出现在浏览器 Network 请求或前端 bundle 中。

## 6. 小程序同步（待实现）

与 [小程序同步 PC 改动](小程序同步pc改动_544a1203.plan.md) 一并交付；在统一留言板 + `rich-text` 落地后接入翻译。

| 项 | 说明 |
|----|------|
| API | `commentTranslateApi(orderId, commentId, targetLang)` → 同 PC 路径 |
| UI | 留言头右侧「翻译」；`translationMap[id] = { html, visible, loading }`；toggle 逻辑同 PC |
| 展示 | 原文 `rich-text` + 译文区 `rich-text`（`translated_html`） |
| locale | `useI18n().locale`；未配置 Key 时 toast 后端 `message` / `GEMINI_NOT_CONFIGURED` |

**小程序验收：**

1. 详情留言旁可点「翻译」，loading 正常；译文出现在原文下，再点可收起。
2. 中/韩界面分别译入对应目标语言。
3. 含图/链接的留言：链接与图片仍可读，仅文字被译。
4. 不新增后端接口；Key 不出现在小程序包内。

## 涉及文件

- 已完成：[`backend/apps/common/gemini_translate.py`](backend/apps/common/gemini_translate.py)、orders 翻译接口、PC [`StageWorkbench.vue`](frontend/src/components/StageWorkbench.vue)
- 待改：[`miniapp/src/pages/order-detail/index.vue`](miniapp/src/pages/order-detail/index.vue)、[`miniapp/src/api/index.js`](miniapp/src/api/index.js)、[`miniapp/src/i18n/zh-CN.js`](miniapp/src/i18n/zh-CN.js)、[`miniapp/src/i18n/ko-KR.js`](miniapp/src/i18n/ko-KR.js)
