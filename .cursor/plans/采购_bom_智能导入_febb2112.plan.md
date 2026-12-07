---
name: 采购 BOM 智能导入
overview: 在订单详情的采购阶段提供一个「智能导入 BOM」入口：标准 Excel 本地直接导入，非标准 Excel、文字 PDF 和扫描 PDF 自动识别并生成可编辑预览。采购确认后新建 BOM 草稿，不覆盖原单。
todos:
  - id: bom-standard-route
    content: 建立标准 XLSX 识别与兼容回归，阻止错列文件被当作标准表写入
    status: completed
  - id: bom-extract-sources
    content: 实现异构 XLSX、文字 PDF、扫描及混合 PDF 的映射与来源定位
    status: completed
  - id: bom-preview-validate
    content: 定义预览、校验、未报价和图片归属规则，并保持保存及导出一致
    status: completed
  - id: bom-import-session
    content: 实现订单级导入任务、权限、幂等确认及失败恢复
    status: completed
  - id: bom-import-ui
    content: 在采购 BOM 区接入统一入口、可编辑预览及中韩文案
    status: completed
  - id: bom-smart-acceptance
    content: 用标准与脱敏异构样本做逐行比对，验证重试、隔离和端到端导出
    status: completed
isProject: false
---

# 采购阶段 BOM 智能导入

## 用户会看到什么
在「订单详情 → 采购 → BOM 区」直接选择 `.xlsx` 或 `.pdf`，**不用先新建空 BOM**。标准 Excel 核对模板后沿用快速导入；其他文件后台识别，显示「原文位置 → 对应 BOM 字段」的可编辑预览。采购可以只看疑点、改列、改行类型或调整物料归属，再点击「确认生成 BOM」。取消或识别失败都不会多出一张 BOM。

保留独立的「上传附件」：只存原文件，不等于提取明细。首版不改变旧 `.xls`、`.csv` 附件上传、PI 带入、采购 PO 提取和历史 BOM。智能导入始终生成新草稿，不合并或覆盖当前 BOM。

## 实现步骤
1. **先分清标准表和非标准表。** [现有 BOM 解析器](backend/apps/boms/import_parser.py) 在 `F3` 表头不匹配时仍继续按固定列读取。改为联合核对品名、规格、数量、单价等关键表头及列位；只有命中标准模板才走原解析器，保留图片、层级和公式，**不调用 Gemini**。保留 [旧工作簿导入接口](backend/apps/boms/views.py) 对标准文件的 `201` 响应；旧接口遇到异构模板明确提示使用智能导入，不再按错列写入。
2. **按文件类型提取，并保留来源。**
   - **非标准 XLSX：** 本地读取可见工作表、表头、合并区、行和图片锚点；让 Gemini 用必要的表头和代表行识别列映射。后台按映射从原单元格取数，不让模型重抄整表。处理多级表头、中韩英别名、重复表头与合计行；多工作表时展示识别出的表段供核对。关键值保留「工作表＋单元格」，不让模型生成 Excel 公式。
   - **文字 PDF：** 在 [后端依赖](backend/requirements.txt) 加入 `pdfplumber` 与 `pypdfium2`，本地提取带坐标的文字和表格；按页识别跨页续表、重复标题和合计。**扫描或混合 PDF** 对缺少有效文字的页面逐页渲染，只把所需表格区域或页面发给现有 Gemini 做视觉识别，返回字段、页码及区域。物料图从原文件提取或裁切，不用 AI 重画；无法确定属于哪一行就提示，不自行挂图。
3. **把识别结果变成采购能核对的数据。** 输出统一为表头、产品行、分组行、物料行、来源、疑点；保存品名、规格、层级、供应商、数量、单价、图片和备注。区分「单件用量／采购总数」「单价／总价」「正式供应商／供应商」；币种不明或混用时提示，不推算汇率。以 `Decimal` 按 BOM 精度重算小计，和原文小计核对。**未识别不等于零**：预览允许空值，关键歧义须修正或排除该行；明确无报价的行允许标记「未报价」，在编辑、汇总和导出中与零元区分。用兼容字段记录缺价状态，历史 BOM 的数值语义不变。相关落点：[模型](backend/apps/boms/models.py)、[序列化与金额](backend/apps/boms/serializers.py)、[导出](backend/apps/boms/document_builder.py)。
4. **把“识别”和“建单”分开。** 新增订单级导入任务，记录原文件、文件指纹、状态、预览与最终 BOM；复用 [采购提取任务](backend/apps/orders/purchase_po_extract.py) 的 RQ `archive` 队列模式和 [现有 Gemini 配置](backend/apps/common/system_settings.py)。在 [BOM 路由](backend/apps/boms/urls.py) 提供上传、查询预览与确认接口。AI 路径只写预览；确认时加锁，复用 [导入服务](backend/apps/boms/import_service.py) 的建草稿和生成附件逻辑。重复提交同一任务返回同一个 BOM，失败可重试，不重复生成附件、不额外带入 PI 产品行。上传、预览、原文和确认都校验 `bom.create` 及当前订单归属。
5. **接入采购页面。** 在 [BomPanel.vue](frontend/src/components/BomPanel.vue) 首屏和编辑器共用智能导入组件，与现有附件上传明确区分。显示处理进度，支持重新打开待核对任务；预览并排展示源单元格或 PDF 页区、目标值和疑点。保持产品行数量与六位小数经过预览、保存、导出不变。请求走 [API 封装](frontend/src/api/index.js)，同步补齐[中文](frontend/src/i18n/zh-CN.js)和[韩文](frontend/src/i18n/ko-KR.js)。

## 风险与验收
- **错列、漏行、串产品：** 用现有 HM-26-235 标准样表及脱敏的换列 Excel、文字 PDF、跨页扫描 PDF 和混合 PDF 制作逐行对照答案。核对产品归属、物料行数、用量、单价、图片及出处；检查重复表头不生成物料、合计行不重复计入。模糊数字必须进入疑点列表，不能以识别成功代替数据正确。
- **资料与资源：** 标准模板外部调用次数为零；异构文件只发送必要样例、文本或页面，日志不记录原文和密钥。沿用 12 MB、2,000 明细行限制，新增 PDF 页数、渲染像素和任务调用预算；文件损坏、加密、超限、模型未配置或超时均给出具体原因，不截断后报成功。不新增 OCR 常驻服务。
- **完整流程：** 自动化测试模拟模型返回值，覆盖标准模板兼容、错列、缺价与零价、`0.015625` 精度、取消、重试、重复确认和跨订单访问；再用真实脱敏样表走一次「上传 → 纠正疑点 → 生成 → 重开 → 导出」人工比对，并记录识别耗时和调用量。标准模板与智能路径分别验收，不把模拟结果当作真实扫描件准确率。