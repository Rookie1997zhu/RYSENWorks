---
name: 全站性能优化
overview: 根据当前代码重新核对 Web、微信小程序、Django/DRF、PostgreSQL/Redis、Gotenberg、Gemini 与 Compose/Caddy 性能现状；先消除索引模型状态漂移并重建基线，再按可确认收益处理库存与图片、外部同步 IO、首屏资源、列表契约、文件夹树请求与查询热点。
todos:
  - id: align-performance-indexes
    content: 同步模型 Meta.indexes 与性能索引迁移并消除迁移状态漂移
    status: completed
  - id: baseline-benchmark
    content: 重新建立前端、API、SQL、外部服务和容器资源基线
    status: completed
  - id: fix-inventory-hotpath
    content: 移除库存列表读时写入，接入有界分页并优化库存图片加载
    status: completed
  - id: bound-external-io
    content: 缩短 Gotenberg 数据库事务并为 Gotenberg/Gemini 增加有界超时、降级与指标
    status: completed
  - id: split-heavy-frontend
    content: 按需加载文档预览回退链、订单详情与富文本重型依赖
    status: completed
  - id: trim-api-and-requests
    content: 精简列表载荷并消除订单、留言、附件和文件夹树的重复请求与确定 N+1
    status: completed
  - id: optimize-growth-queries
    content: 基于 EXPLAIN 优化索引、分页和通知查询
    status: completed
  - id: tune-runtime-verify
    content: 调整缓存、Gunicorn、Caddy、连接与日志并复测
    status: completed
isProject: false
---

# 全站性能优化方案

## 当前核对结论
- 已完成：订单、通知、库存性能索引迁移已拆回各自 app，`sqlmigrate` 验证通过；订单列表已有 20 条分页和未读数子查询；Caddy 已启用 zstd/gzip 与媒体缓存；Gunicorn worker/thread/timeout 已参数化；[frontend/src/utils/fileDownload.js](frontend/src/utils/fileDownload.js) 的失效导入已修复。
- 新阻塞：性能索引只存在于 migration，尚未同步到对应模型的 `Meta.indexes`；当前执行 `makemigrations --check --dry-run` 会为订单、通知、通知已读和库存流水生成删除索引迁移，必须先消除模型与迁移状态漂移。
- 仍未完成：库存 GET 读时写库且无分页；库存列表一次性加载原图且无懒加载/缩略图；`mammoth`/`xlsx`、订单详情、Quill 和 Element Plus 仍进入默认订单路由依赖链；订单列表仍返回 `image_html`；通知/用户/留言/附件 N+1、无界列表和操作后重复 GET 仍存在。
- 新增风险：附件上传在数据库事务内同步等待 Gotenberg，最长可占用事务、数据库连接和 Gunicorn 线程约 120 秒；Gemini 翻译同样是同步外部 IO，尚无明确超时、限流与服务端结果复用策略。
- 新增范围：阶段文件夹树使每次阶段切换同时请求附件、文件夹和订单级留言；文件夹/附件操作后仍会重拉子资源并触发父级订单与客户刷新，需将 [frontend/src/components/StageFileTree.vue](frontend/src/components/StageFileTree.vue) 纳入局部更新和请求去重。

## 范围与原则
- 覆盖 Web 前端、微信小程序、后端 API、ORM/索引、Redis、Gotenberg、Gemini、Gunicorn、Caddy 与 Compose。
- 优先修复索引状态漂移、库存列表读时写入与图片加载、事务内外部 IO、默认订单页重型依赖、列表大载荷/N+1、交互后的重复请求。
- 不引入微服务、Kafka、Kubernetes；Redis 缓存只在 profiling 证明热点后增加。
- Gotenberg 首轮优先采用“缩短事务 + 有界超时 + 失败降级”，只有压测证明同步转换仍阻塞并发时才引入后台队列。

## 实施顺序
1. **消除索引状态漂移并重建基线**：在订单、通知、通知已读和库存流水模型的 `Meta.indexes` 中声明现有性能索引，使模型状态与已拆分迁移一致；`makemigrations --check --dry-run` 必须无待生成迁移。确认 Web 可构建后，重新记录默认订单页 chunk/gzip、Web Vitals，以及库存、订单、通知、排期、附件上传、Gemini 翻译的 p50/p95、响应体、SQL 数量、外部调用耗时和容器资源。
2. **修复库存热路径与图片加载**：移除 [backend/apps/inventory/views.py](backend/apps/inventory/views.py) `list()` 中逐产品 `get_or_create`，在物料创建路径保证库存行存在，并恢复分页/筛选；前端 [frontend/src/views/InventoryView.vue](frontend/src/views/InventoryView.vue) 同步分页契约。库存列表使用缩略图或受控尺寸资源并启用懒加载，限制上传图片大小/尺寸，在弹窗关闭与组件卸载时释放 Blob URL，避免全量原图下载和长驻内存。
3. **约束外部同步 IO**：缩小 [backend/apps/orders/views.py](backend/apps/orders/views.py) 附件上传事务范围，使原文件和业务记录先完成短事务，再执行 Gotenberg 转换；保留失败不阻塞上传的降级。为 Gotenberg 记录文件大小、转换耗时和失败率；为 [backend/apps/common/gemini_translate.py](backend/apps/common/gemini_translate.py) 增加有界超时、输入上限、按用户限流和耗时指标，同一留言重复翻译是否缓存由命中率决定。
4. **瘦身默认订单路由**：将 [frontend/src/utils/filePreview.js](frontend/src/utils/filePreview.js) 的 `mammoth`/`xlsx` 改为无 PDF 副本且用户点击回退预览时才动态加载；异步加载订单详情工作台与 [frontend/src/components/RichTextEditor.vue](frontend/src/components/RichTextEditor.vue)，再以 bundle analyzer 判断 Element Plus 是否值得按需化。PDF 预览保持服务端 Gotenberg + iframe，不增加 pdf.js。
5. **收紧列表契约与请求链**：拆分订单列表/详情 serializer，Web 与小程序列表去掉 `image_html`、长正文和不用的嵌套字段；为客户、产品、用户、库存与长留言补分页/筛选；让 [frontend/src/views/OrderListView.vue](frontend/src/views/OrderListView.vue)、[frontend/src/components/StageWorkbench.vue](frontend/src/components/StageWorkbench.vue) 和 [frontend/src/components/StageFileTree.vue](frontend/src/components/StageFileTree.vue) 使用 mutation 返回值局部更新，避免文件/文件夹操作后重拉附件、文件夹、订单和客户，并避免阶段切换重复获取订单级留言。
6. **消除确定的 N+1 并优化增长查询**：通知 `is_read` 与用户 `wechat_bound` 改 `Exists` 注解；留言预取作者、附件预取上传人/审核人；通知未读统计和批量已读改为数据库反连接或有界批次。阶段文件夹树需要一次返回完整层级，不强行使用普通分页；为单订单/阶段设置合理数量上限，规模增长后用邻接表一次构建树，避免递归过滤产生 O(N²)。对订单时间排序、附件 `(order, stage)`、库存流水与排期查询先做 EXPLAIN，再只保留能命中真实查询的索引；仅在真实存在深页访问时评估 cursor 分页。
7. **补齐剩余传输与并发配置**：保留现有 Caddy 压缩、媒体缓存和 Gunicorn 参数化；新增 Vite hashed assets 的长期 immutable 缓存与 `index.html` no-cache、上传大小限制、数据库连接复用、Docker 日志轮转、backend/Gotenberg 健康检查。具体 worker、连接数和资源上限以宿主 CPU/内存和压测结果定参。
8. **复测与回归**：使用与新基线相同的数据量和并发场景，对比查询数、外部调用耗时、响应体、p95、首屏资源与错误率；达不到收益或复杂度明显上升的项回退。

## 风险与边界
- 列表分页和轻量 serializer 会改变前端数据契约，必须同步 Web 与小程序并保留兼容路径。
- 索引会增加写入与迁移成本；未通过 EXPLAIN 证明价值的不添加。
- 通知模型是否需要接收人/保留期涉及业务口径，先以查询和索引优化为主，不擅自重构通知语义。
- Gotenberg 转换移出长事务后，必须保证原附件成功、转换失败和 PDF 保存失败三种状态均可恢复；首轮不为此引入复杂队列。
- Gemini 翻译需即时返回，不放入后台队列；缓存 key 必须包含留言内容版本、目标语言和模型，避免返回过期译文。
- 阶段文件夹需要完整树结构，不能机械套用列表分页；优先限制单阶段节点数量并保持树构建有界。
- 库存缩略图不能覆盖原图下载/预览需求；上传限制、缩略图生成和原图保留策略需保持兼容。
- 不承诺未经 Benchmark 的毫秒级收益。

## 验收标准
- `makemigrations --check --dry-run` 无模型状态漂移；后续迁移不会误删现有性能索引。
- Web 前端可稳定构建，新基线基于当前代码重新记录，不沿用新增 PDF/Gemini/阶段文件夹/库存图片功能前的数据。
- 库存列表查询数不再随产品数量线性增长，GET 不再写库并有有界分页；列表不一次性下载全部原图，Blob URL 在关闭或卸载时释放。
- Gotenberg 网络等待不再处于数据库长事务内；转换超时/失败时原附件仍上传成功且有可追踪日志，压力测试中数据库连接不被转换任务长期占用。
- Gemini 翻译具备明确超时、输入上限、限流和耗时/失败指标；是否缓存由压测与命中率证据决定。
- 默认订单路由不再预加载 `xlsx`/`mammoth`，未打开详情时不加载 Quill；PDF 副本和无副本回退预览均可用。
- 通知列表不再每行额外查询已读状态；订单列表响应不含富文本正文。
- 留言、附件和文件夹操作后不再无条件全量重拉订单、客户、附件与文件夹；阶段切换不重复获取未变化的全订单留言；文件夹树构建复杂度和节点数量保持有界。
- Vite hashed assets、Django 静态文件和媒体文件具备各自正确的压缩与缓存策略；Gunicorn、数据库连接和日志参数均可配置，backend/Gotenberg 健康检查有效。
- 所有收益均用前后对比数据确认，并完成 Web、小程序、核心 API 回归。