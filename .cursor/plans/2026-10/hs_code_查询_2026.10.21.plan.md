---
name: HS CODE 查询
overview: 在首页顶栏增加「HS CODE」查询页。官方标准化 Excel 用服务器命令导入 PostgreSQL，内部人员可以按编码或韩英文搜索、按 2/4/6/10 位分类浏览，并查看官方名称、标准品名和税率候选。第一版不做后台上传、中文辅助搜索、常用编码，也不接出货单。
todos:
  - id: hs-model
    content: 新建 hs_codes app、五个模型和迁移，并加入 INSTALLED_APPS
    status: completed
  - id: hs-import
    content: 实现 import_hs_data 命令：校验、dry-run、事务内分批替换
    status: completed
  - id: hs-api
    content: 实现搜索、分类树、详情、税率和数据来源接口，客户拒绝
    status: completed
  - id: hs-tests
    content: 补编码规范化、搜索、税率、权限和导入回滚测试
    status: completed
  - id: hs-page
    content: 新增 HsCodeView 页面、顶栏与抽屉入口、前端请求和中韩文案
    status: completed
  - id: hs-deploy
    content: 更新前后端，在容器内导入数据并核对行数和样例查询
    status: completed
isProject: false
---

# HS CODE 查询

在顶栏增加内部菜单「HS CODE」，放在「体积计算」后面。数据来自 [标准化 HS CODE 数据.xlsx](标准化%20HS%20CODE%20数据.xlsx)，页面只做官方资料检索。功能范围参照 [韩国 HS CODE 全品类查询系统.html](韩国%20HS%20CODE%20全品类查询系统.html) 第 03 节里的 P0 查询项。它不判断商品最终归类，不计算税额，也不承诺 FTA 一定适用。

## 已核对的数据

- `HS_CODES` 12,469 行，`hs_code` 都是 10 位文本，保留前导零。韩英文名称最长约 520 字。
- `PRODUCT_NAMES` 26,873 行，一个编码可以有多条标准品名，用 `hs_code + name_id` 区分。
- `HS_CATEGORIES` 11,327 行，比编码主表少，部分编码没有层级名称。`subheading_6` 有 3,395 行为空。
- `HS_TARIFFS` 380,216 行，平均每个编码约 34 条，共有 224 种 `tariff_type`。税率可能是整数或小数，同一编码不能去重。
- `IMPORT_METADATA` 有各表官方日期和导出行数，可以用来核对导入数量。
- 数据文件约 14.8 MB，不提交到 git。

## 范围

做：

- 后端新增 `backend/apps/hs_codes`：模型、迁移、只读查询接口和导入命令。
- 前端新增 [frontend/src/views/HsCodeView.vue](frontend/src/views/HsCodeView.vue)，并在桌面顶栏和手机抽屉加入「HS CODE」。路由 `/hs-codes`，`meta.denyCustomer: true`。
- 内部角色都可以查询，客户不能访问菜单和接口。

不做：

- 不做管理后台上传、差异预览和在线切换，数据只用服务器命令更新。
- 不做中文辅助搜索、同义词、人工翻译，也不做员工收藏或已核实标记。
- 不改出货单里手填的 HS CODE，也不从查询页回填订单或出货单。
- 不把 224 个 `tariff_type` 猜成中文名称。页面显示官方代码，并说明需结合官方字典核对。
- 小程序不加。

```mermaid
flowchart LR
  excel["标准化 HS CODE 数据.xlsx"] --> command[import_hs_data]
  command --> db[(PostgreSQL)]
  page[HsCodeView] --> api["/api/hs/*"]
  api --> db
```

## 数据与导入

新 app [backend/apps/hs_codes](backend/apps/hs_codes) 加入 [backend/config/settings.py](backend/config/settings.py) 的 `INSTALLED_APPS`。

模型保留官方字段名，不覆盖官方名称：

- `HsCode`：`hs_code` 为 10 位主键，保存韩英文名称、有效期、数量单位、重量单位、说明和来源文件。
- `HsProductName`：`hs_code + name_id` 唯一，保存标准品名、规格、`detail`、有效期和 `purpose_type`。
- `HsCategory`：保存 2/4/6/10 位层级名称和商品性质分类。
- `HsTariff`：使用自增主键，按 `hs_code, effective_from, effective_to` 建组合索引。`rate_raw`、`amount_per_unit`、`base_price` 用 Decimal，空值保持为空。
- `HsImportMeta`：保存当前数据集名称、源文件、工作表、官方日期、行数、导入时间和导入人。

导入命令 `python manage.py import_hs_data <xlsx路径> [--dry-run]`：

1. 用 `openpyxl` 只读模式逐行读取。先检查 5 张表和表头，再检查编码是否为 10 位数字、日期是否合法、税率是否为数字。
2. 用 `IMPORT_METADATA` 核对编码、标准品名、分类的行数。税率行数与原型说明里的 380,216 行同时输出。
3. `--dry-run` 只输出检查结果，不写数据库。
4. 正式导入在一个事务里清空旧快照，再分批 `bulk_create`。任何一步失败都整体回滚，线上继续使用上一套数据。

生产首次导入在后端更新后执行：先用 `docker compose cp` 把文件复制到后端容器的 `/tmp`，再运行 `docker compose exec backend python manage.py import_hs_data /tmp/标准化 HS CODE 数据.xlsx`。

## 查询接口

都走 `IsAuthenticated` 和 `IsNotCustomerRole`，响应使用现有 `{code, message, data, request_id}`。

- `GET /api/hs/search/?q=&page=`：编码会去掉点、横线和空格后再匹配。纯数字查询按编码精确匹配，再按前缀匹配；文字查询同时查编码主表和标准品名里的韩英文名称。结果按编码合并，排序依次是编码精确、编码前缀、名称匹配。分页沿用 `StandardPagination`，不返回税率。
- `GET /api/hs/tree/?prefix=`：没有前缀时返回 2 位章节，之后逐层返回 4 位、6 位和 10 位。层级名称来自 `HsCategory`；缺 6 位名称时，直接从 4 位进入 10 位。没有层级名称的编码只显示编码和官方名称。
- `GET /api/hs/codes/<hs_code>/`：返回官方名称、单位、有效期、全部标准品名、层级和商品性质分类。
- `GET /api/hs/codes/<hs_code>/tariffs/?date=&all=`：默认只返回当天有效的税率；`all=1` 返回该编码全部候选。没有记录时返回空列表，页面显示「暂无匹配数据」，不显示 0%。
- `GET /api/hs/meta/`：返回当前数据来源、官方日期、导入时间和行数。

## 页面

- 顶部写当前数据来源和官方日期，并说明结果只供查询参考，不构成归类或税务意见。
- 「搜索」页签：输入编码、韩文或英文。中文暂时搜不到，空结果提示改用编码或韩英文。
- 「分类浏览」页签：按 2 位、4 位、6 位、10 位逐层展开，点到 10 位后查看详情。
- 详情抽屉：官方韩英文名称、单位、有效期、标准品名和规格、层级和性质分类、税率候选。税率区可以选日期，也可以查看全部。
- 前端请求加到 [frontend/src/api/index.js](frontend/src/api/index.js)。路由放进 [frontend/src/router/index.js](frontend/src/router/index.js)，顶栏和抽屉入口放进 [frontend/src/views/AppLayout.vue](frontend/src/views/AppLayout.vue)。
- 界面文案补进 [frontend/src/i18n/zh-CN.js](frontend/src/i18n/zh-CN.js) 和 [frontend/src/i18n/ko-KR.js](frontend/src/i18n/ko-KR.js)。官方数据内容按原文显示，不翻译。

## 风险与缓解

- 列表与查询：编码和品名约 4 万行，第一版用编码前缀和 `icontains` 搜索，并强制分页。税率表 38 万行，只按单个编码查询，并使用组合索引。上线后如果文字搜索明显变慢，再评估 PostgreSQL trigram 索引。
- 导入失败：先校验，再在一个事务里替换，失败不会留下半套数据。导入期间旧数据仍可查询。
- 数据被误读：页面不显示税额、不判断适用条件，税率代码显示原文。没有税率记录时明确显示「暂无匹配数据」。
- 数据体积：Excel 不进 git 和镜像。数据库会多出约 40 万行，现有数据库备份会相应变大。

## 验收标准

1. 内部账号能从顶栏和手机抽屉进入 HS CODE 页面；客户看不到入口，直接访问页面会被拦回，请求接口返回 403。
2. 输入 `0101.21-1000`、`0101 21 1000` 和 `0101211000` 都能找到同一编码，前导零不丢。
3. 搜索 `Horses for racing` 或 `경주말` 能找到 `0101291000`。搜索只出现在标准品名里的名称时，也能找到对应编码。
4. 分类浏览能从 `01` 逐层进入 10 位编码。缺少 6 位名称或层级名称时页面不报错。
5. 同一编码的多条税率全部保留；按日期筛选只显示当日有效的记录；没有税率时显示「暂无匹配数据」。
6. 导入命令的 `--dry-run` 不写库。表头错误或行数不符时命令失败，原有数据不变。
7. 后端测试覆盖编码规范化、名称搜索、分页、客户 403、多条税率、无税率，以及导入成功和失败回滚。

确认后按该范围实现。