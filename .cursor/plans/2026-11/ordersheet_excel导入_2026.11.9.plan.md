---
name: Ordersheet Excel导入
overview: 第一期只做 Ordersheet：上传本系统模板结构的 Excel，解析写入头字段与明细行，再自动排队一键生成，保证后续 PI/出货单 prefill 能读到结构化数据。
todos:
  - id: os-import-parser
    content: 新增 Ordersheet 系统模板解析模块 + roundtrip/夹具测试
    status: completed
  - id: os-import-api
    content: POST import-document：写库覆盖明细并入队 generate
    status: completed
  - id: os-import-frontend
    content: OrdersheetPanel 导入按钮 + API/i18n + 覆盖确认
    status: completed
  - id: os-import-prefill-check
    content: 覆盖导入后 prefill 仍可读新明细的回归测试
    status: completed
isProject: false
---

# Ordersheet「解析进表再生成」导入（一期）

## 目标与范围

**做**
- 在 Ordersheet 编辑区增加「导入」：上传 **本系统一键生成/导出同结构** 的 `.xlsx`
- 后端按 [`document_builder.py`](backend/apps/ordersheets/document_builder.py) 的写出规则反向解析，写入 `Ordersheet` 头字段 + `OrdersheetItem` 明细
- 导入成功后 **自动入队** 现有 `generate-document`，用结构化数据再生成正式附件（关联链路仍走 DB，不读 Excel）
- 权限与现有编辑一致（`ordersheet.edit` / 现有 `canWrite`）

**不做（本期）**
- PI / BOM / 出货单导入（二期再复用同一套路）
- 任意本地表头兼容、非系统模板猜列
- 不改 `prefill_from_ordersheet` 关联逻辑本身（导入只负责把数据写进 Ordersheet）
- 不把 Univer 在线改表直接回写库（仍以「导入 Excel / 表单编辑」为写库入口）

**已拍板口径**
- 范围：1A 仅 Ordersheet
- 格式：2A 只认系统模板结构

```mermaid
flowchart LR
  upload["上传系统模板 xlsx"] --> parse["按 document_builder 规则解析"]
  parse --> writeDb["覆盖头字段 + 明细行"]
  writeDb --> gen["入队 generate-document"]
  gen --> file["单据区附件更新"]
  writeDb --> prefill["后续 PI/出货创建仍 prefill 读 DB"]
```

## 解析契约（与生成器对齐）

依据 [`document_builder.py`](backend/apps/ordersheets/document_builder.py)：

| Excel | 库字段 |
|---|---|
| 客户展示等头区（与现写单元格一致，如 note=`H2`、日期 `F2`/`G2` 等） | `customer_display` / `order_date` / `export_date` / `note` / `design_issue` |
| 数据起始行 `FIRST_DATA_ROW = 5`，A=序号，B=description，E=model_no，F=quantity，G=spare_quantity，H=note_link | `OrdersheetItem.*` |
| 空序号且关键列为空 → 明细结束 | — |

校验：扩展名/类型；能打开 workbook；存在预期 sheet；第 5 行起至少 1 行有效明细。失败返回稳定错误码（如 `ORDERSHEET_IMPORT_INVALID_TEMPLATE` / `ORDERSHEET_IMPORT_EMPTY`）。

**图片（一期定案）**：优先尝试按行锚点抽浮动图写入 `OrdersheetImage` 并挂到行；抽不到则该行 `image=null`，接口返回 `warnings`（如「第 N 行图片未导入」），不阻断文字明细。用户可在表单里补传图。

**明细覆盖策略**：导入确认后 **整表替换** 该 Ordersheet 的 items（事务内删旧建新），避免半旧半新行号错乱。

## 实现步骤

1. **后端解析模块**  
   新增 [`backend/apps/ordersheets/import_parser.py`](backend/apps/ordersheets/import_parser.py)（命名可微调）：复用 `FIRST_DATA_ROW` 等常量（从 `document_builder` 导入，避免两套坐标）。输出结构化 dict：`header` + `items[]` + `warnings`。单测用「先 generate 再 import」或固定夹具 xlsx 断言字段。

2. **后端写入 + API**  
   - `POST /api/ordersheets/<id>/import-document/`（multipart `file`）  
   - View：权限校验 → 解析 → `transaction.atomic` 更新头字段、替换 items/图片 → 将 `generation_status` 置 pending 并入队现有 task（与 [`OrdersheetGenerateDocumentView`](backend/apps/ordersheets/views.py) 同源）  
   - 成功返回更新后的 Ordersheet 序列化 + `warnings`  
   - URL 挂在 [`backend/apps/ordersheets/urls.py`](backend/apps/ordersheets/urls.py)

3. **前端**  
   - [`OrdersheetPanel.vue`](frontend/src/components/OrdersheetPanel.vue)：在「一键生成」旁增加「导入」；选文件 → 确认「将覆盖当前明细」→ 调 API → 刷新表单与单据列表/轮询生成状态  
   - [`frontend/src/api/index.js`](frontend/src/api/index.js) 封装  
   - [`zh-CN.js`](frontend/src/i18n/zh-CN.js) / [`ko-KR.js`](frontend/src/i18n/ko-KR.js) 补文案与错误码

4. **测试**  
   - 合法系统模板：头+多行明细写入正确，并触发 generate 入队  
   - 非法/空表：稳定错误码  
   - 导入后 `latestOrdersheetFor` / 现有 prefill 用例仍能读到新明细（可复用 [`tests_ordersheet_api.py`](backend/apps/ordersheets/tests_ordersheet_api.py) 的 prefill 断言思路）

## 风险与缓解

命中面：文件上传、异步生成队列、写库覆盖。

- **模板漂移**：解析坐标与 `document_builder` 共用常量；生成器改列时同步改解析，并加「generate→import roundtrip」测试兜底。  
- **覆盖误操作**：前端二次确认；仅覆盖当前打开的那张 Ordersheet。  
- **图片丢失**：warnings 明示；不阻断关联（关联主要靠 description/model_no/quantity）。  
- **公式单元格**：数量等读 `data_only=False` 下的字面值；若为公式则取已缓存值或按空/失败提示（系统模板写出多为字面值）。  
- **体积**：限制单文件大小（对齐项目既有上传上限）；当前单据行数通常不大，无需分页优化。

## 验收标准

1. 用本系统生成的 Ordersheet xlsx（可本地改文字/数量后）导入，表单明细与头字段与文件一致。  
2. 导入后自动重新生成，单据区出现新附件。  
3. 导入后新建 PI/出货并勾选从 Ordersheet 预填，明细来自导入后的 DB 数据。  
4. 非 xlsx / 非系统结构 / 无明细 → 失败且有可读错误，不改原数据。  
5. 无编辑权限不可导入。

## 建议的下一步

确认本 plan 后按 `feature-implementation` 实现一期；PI/出货/BOM 导入列为二期，复用同一「parser + 覆盖明细 + 再生成」骨架。
