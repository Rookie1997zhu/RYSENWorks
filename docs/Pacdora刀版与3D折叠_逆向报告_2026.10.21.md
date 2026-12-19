# Pacdora 刀版显示与 3D 展开/闭合 — 逆向分析报告

| 项 | 内容 |
|---|---|
| 目标页面 | https://www.pacdora.cn/dielines-detail/custom-dimensions-flip-top-boxes-mailer-dieline-150010 |
| 分析日期 | 2026-10-21（初版）；2026-10-27 增补「预设模板存储形式」验证 |
| 工具 | REA（`analyze_web_bundle` + `capture_browser_scenario` 网络正文 + 客户端脚本静态拆解） |
| 分析范围 | 2D 刀版显示、3D 纸盒展开/闭合、预设模板存储形式、相关模块与数据流 |
| 结论置信度 | 客户端渲染与交互：**已观测**；预设模板对前端暴露的存储/下发形态：**已观测**；服务端刀版几何生成算法：**未覆盖** |

---

## 1. 结论摘要

图中界面是 **Vue SPA + 自定义 SVG 刀版编辑器 + Three.js 折叠预览**，不是 Electron，**无 IPC**。

| 现象（截图） | 实现方式 |
|---|---|
| 左侧蓝/红/绿刀版线 + 毫米尺寸 | 服务端下发刀版 JSON → 前端 SVG 描边 + `sizeArrowData` 标注 |
| 右上 3D 牛皮纸盒 +「展开—闭合」滑块 | Three.js 面片树 + `AnimationMixer`，滑块 0–100 映射动画时间 |

刀版几何（路径、折线、动画关键帧）由 **服务端** 按尺寸参数生成；浏览器只负责 **画线、贴图、播放折叠**。

**预设模板不是前端内置的 DXF/AI 文件。** 对浏览器而言，模板是「目录元数据 JSON + 项目种子 JSON + 参数化刀版 JSON（API）+ CDN 预览图 / 预烘焙 Three.js 场景」的组合；编辑时的权威几何是 `/api/v2/project/knife` 返回的 JSON，不是 DXF。

---

## 2. 目标与方法

### 2.1 分析问题

1. 左侧刀版（割线 / 折线 / 出血 / 尺寸箭头）如何开发出来？
2. 右侧纸盒 3D「展开 / 闭合」效果如何实现？
3. （2026-10-27 增补）预设模板的具体存储 / 下发形式是什么？

### 2.2 方法与证据

- 用带 CDP 的 Chrome 打开目标页，REA `analyze_web_bundle` 解析前端资源图。
- Evidence：`ev_9e23546b1cbe01e5cfdea9e0f2e9dd5d24350a4f581fc3bc511114bac185c35e`  
  - 84 个脚本，0 解析失败，约 136 万 AST 节点，`completeness: complete`（相对本次 bundle 图）
- 对关键 chunk 做静态阅读与字符串定位：`Dieline-*`、`pacdora-3d-*`、`pacdora-editor-*`、刀版详情 `App-*`、`pacdora-login-*`（含 `ModelCollapse`）。
- 2026-10-27：REA `capture_browser_scenario` 打开同一 `nameKey` 详情页，保留 `network` 响应正文（`response_body: true`）。  
  Evidence：`ev_79134d2c86fca940537fa13275f950af4ecc2731fbb07668965eacaa144853fa`（`confidence: observed`）。  
  并直接拉取 `demoProjectDataUrl` 指向的 CDN JSON 核对场景格式。

### 2.3 明确不在范围内的内容

- 服务端如何根据长宽高生成刀版路径与折叠关键帧（后端算法未暴露）。
- 服务端数据库表结构 / 对象存储桶内部布局（仅见对前端暴露的 HTTP 契约与 CDN URL）。
- 复刻完整刀版引擎或导出算法（本报告仅做架构与调用链说明，不提供可直接抄库的几何实现）。

---

## 3. 应用形态与模块地图

### 3.1 应用形态

| 判断 | 依据 |
|---|---|
| Vue 单页应用 | 入口与组件式 chunk、`vue-*` 依赖 |
| 资源前缀 | `/_pacui/assets/` |
| 非 Electron | 关键包无 `ipcRenderer` / `ipcMain` / `contextBridge` |
| 无跨进程 IPC | 同上；`require("path"|"fs"|"crypto")` 在打包图中未解析为真实 Node 边 |

### 3.2 关键模块（按职责）

| 模块 / 资源（hash 随构建变化） | 职责 |
|---|---|
| `zh-CN/dielines-detail/index-*.js` | 刀版详情路由入口 |
| `App-*.js`（刀版详情壳） | 布局：左侧菜单、中部 2D、右侧 3D+导出 |
| `pacdora-editor-*.js` | 2D SVG 刀版草图、尺寸箭头、图例、工具条 |
| `Dieline-*.js` | 离屏 Canvas 刀版绘制（给 3D 材质贴图） |
| `Clip-*.js` | 2D 路径/画布原语（`M/L/Z` 命令列表） |
| `pacdora-3d-*.js` + `three` | 3D 场景、刀版面片树、折叠动画、尺寸标注 mesh |
| `UseD3-*.js` | 按场景名创建/复用 3D 实例（预览、编辑、渲染等） |
| `pacdora-login-*.js` 内 `ModelCollapse` | 「展开 / 闭合」滑块 UI（0–100） |
| `exportEffect-*.js` | 状态、默认线色、项目保存相关 |

### 3.3 数据接口（客户端可见）

| 接口 | 用途 |
|---|---|
| `GET/PUT /api/v2/projects` | 项目读写 |
| `GET /api/v2/project/knife` | 刀版几何（含 bleed、导出类型等） |
| `GET /api/v2/models/preview` | 预览模型与图层 |

刀版 JSON 中与显示相关的核心字段（按层）：`bleeds`、`cuts`、`folds`、`holes`、`faces`（含 `dlist`）、`totalX/totalY`、`bleedline`、`sizeArrowData`、`thickness`、`animation`、`folds`（3D 父子铰链）。

---

## 4. 2D 刀版显示 — 逆向结论

### 4.1 双通道渲染

同一份刀版数据在前端有两条绘制路径：

```
                    ┌─ SVG 刀版草图（用户所见主视图）
  knife JSON ──────┤
                    └─ Canvas Dieline（离屏，供 3D 贴图 / 截图）
```

**主视图（截图左侧）是 SVG**，不是 `Dieline` 的 Canvas。

### 4.2 SVG 路径与线型

1. 服务端路径命令列表 `{ mtd: "M"|"L"|"Z", x, y }` 经 `dlist_to_d` 转为 SVG `d`。
2. 折线：优先用 `x1,y1,x2,y2` 画 `<line>`，或 `path` + 虚线。
3. 图例文案（i18n）：出血线 / 割线 / 折线（`Tool.BLEED` / `TRIM` / `CREASE`）。

**默认线色（`exportEffect` 中调色板）：**

| 类型 | 颜色 | 截图对应 |
|---|---|---|
| bleed（出血） | `#46ba00` | 绿色轮廓 |
| trim（割线） | `#2028b0` | 蓝色轮廓 |
| crease（折线） | `#fa0000` + `stroke-dasharray` | 红色虚线 |

用户可在底部工具条改线色；开关可控制是否显示出血、总体尺寸、基础尺寸、批注等。

### 4.3 尺寸箭头（62 mm / 202 mm / 315 mm）

- 数据字段：`sizeArrowData`（过滤 `lineName ∈ {W, L, H}`）。
- 组件根据 `p1/p2/rotate/center/lineLength` 画箭头与文字，单位默认 `mm`。
- 修改长宽高时：前端同步改 `sizeArrowData.lineLength`，再请求服务端用新参数重算刀版。
- **注意：** `Dieline` Canvas 类有 `isShowSize`，但 `drawDieline` **不画**毫米箭头；箭头只在 SVG 草图层。

### 4.4 离屏 Canvas（`Dieline` 类）

用于生成内外侧贴图层（`element` / `metalness` / `normal` / `clearcoat`），颜色常量略有不同：

| 类型 | Canvas 常量色 |
|---|---|
| 出血 | `#68b82e` |
| 割线 | `#2028b0` |
| 折线 | `#ff0000`，`lineDash: [5,5]` |

线宽约为 `totalX/400`。`inside` 侧会 `flipX`。背景可铺材质图或面填充色。

### 4.5 2D 工具条行为（与截图底部栏对应）

- 选择 / 平移（手型）
- 缩放（百分比，约 60%–200%）
- 线色拾取
- 尺寸与出血显示开关

图例组件同时展示制造尺寸 / 内尺寸 / 外尺寸（依模型 `IsOnlyManufacture` 等配置裁剪）。

---

## 5. 3D 展开 / 闭合 — 逆向结论

### 5.1 场景装配

```
View3d
  └─ UseD3.init(container, name=预览实例)
       └─ 装入 Project{ project, knife, modelSetting }
            └─ group（刀版模型根）
                 ├─ faces → 网格
                 ├─ folds → 父子挂接 + 铰链点
                 └─ animations → Three.js AnimationClip
```

- 默认姿态：`group.tick(100)`（闭合），再 `focusObject3D`。
- 材质：刀版 Canvas 贴图 + 牛皮纸等 PBR 参数；非会员可加水印。

### 5.2 面片与折线层次

装载 `knife` 时大致逻辑：

1. 读取 `faces`、`folds`、`thickness`（默认约 1.5）、`animation`、`totalX/Y`。
2. 每个面生成网格（含 `dlist`、孔洞、边缘等）。
3. 折线命名形如 `面A_面B`：子面 mesh 挂到父面下；铰链坐标取折线点，Y 轴按 `totalY - y` 翻转。
4. 动画步骤中 `action === "rotate"` 且转角绝对值 `> 45°` 时，拆成多个 45° 步进，余角保留。

**折叠关键帧来自服务端 `knife.animation`，前端不现场求解纸盒运动学。**

### 5.3 滑块 UI → 动画时间

| 组件 | 位置 | 行为 |
|---|---|---|
| `ModelCollapse` | `pacdora-login` 包内 | 左「展开」= 0，右「闭合」= 100；中间滑块 `on-change` |
| `View3d` | 刀版详情 `App` | `onOnChange` → `group.tick(百分比)` |

文案来自 i18n（如 `Tool.open` / `Tool.close` →「展开」「闭合」；另有 `renderCommon.openFully` / `closeFully` 提示）。

### 5.4 `tick` 核心算法（客户端）

伪代码（与打包后逻辑等价）：

```text
tick(progress /* 0..100 */):
  if group 无 animations: return
  clip = animations[0]
  mixer = new AnimationMixer(group)
  action = mixer.clipAction(clip)
  action.clampWhenFinished = true
  action.loop = 常量循环模式
  action.time = lerp(progress, 0, 100, 0, clip.duration)
  action.play()
  mixer.update(delta)
  group.userData.aniProgress = progress
```

线性映射：`X6(r,e,t,n,i) = (r-e)*(i-n)/(t-e)+n`。

编辑器侧还有 `getAnimateCommand`，把 `tick` 包装成可撤销的「AnimateModelCommand」；详情预览页主要是直接 `tick`。

### 5.5 与相机旋转的区分

| 交互 | 机制 |
|---|---|
| 展开/闭合滑块 | 改盒型折叠进度（`tick`） |
| 拖拽 /「3D」提示 | 相机或物体旋转；埋点 `dieline_dieline_preview_rotate` |
| `setRotationAnimation` | 相机绕 Y 自转，**不是**盒型开合 |

---

## 6. 端到端数据流

```
用户改 L/W/H 或厚度
        │
        ▼
PUT /api/v2/projects（或带 openParams）
        │
        ▼
服务端重算 knife（路径 + sizeArrowData + animation）
        │
        ├──────────────────┬────────────────────┐
        ▼                  ▼                    ▼
   SVG 2D 重绘      Canvas 贴图重绘      3D reload / tick(100)
   （线色+箭头）     （内外侧材质）       （闭合预览）
```

滑块仅在本地改 `tick` 进度，一般不触发刀版几何重算。

---

## 7. 预设模板存储形式（2026-10-27 验证）

### 7.1 验证结论（已证实）

打开  
`/dielines-detail/custom-dimensions-flip-top-boxes-mailer-dieline-150010`  
时，REA 捕获到的关键响应均为 **`application/json`**，状态 200。预设模板对前端的形态是 **多资源组合**，而不是「一个 DXF/AI 文件就是模板」。

| 角色 | 观测到的载体 | 地址 / 接口（本页实例） | 作用 |
|---|---|---|---|
| 目录元数据 | JSON API | `GET /api/v2/models/details?nameKey=custom-dimensions-flip-top-boxes-mailer-dieline-150010` | 模板身份、默认尺寸、分类、预览图 URL、`modeSetting`、`gltf` UUID、`demoProjectDataUrl` |
| 项目种子 | JSON API | `GET /api/v2/models/preview?id=1` | 图层默认材质/出血/厚度、`design_list` 等可编辑项目初值（**不含**完整割折线几何） |
| 参数化刀版（编辑权威源） | JSON API | `GET /api/v2/project/knife?id=1&bleed=5&export_type=model` | `cuts`/`folds`/`bleeds`/`faces.dlist`/`animation`/`sizeArrowData` 等路径命令列表 |
| 厚度/口径约束 | JSON API | `GET /api/v2/modes/category/cal?cate_id=1&width=202&height=62&length=315` | 厚度上下限等 |
| 预览位图 | OSS 图片 URL | `https://oss.pacdora.cn/preview/dieline-150010.png`、`mockup-150010.jpg` | 列表/SEO 预览，非可编辑几何 |
| 预烘焙 3D 演示场景 | CDN JSON（Three.js `Object3D.toJSON`） | `https://cloud.pacdora.com/demoProject/150010.json`（约 4.9 MB） | `metadata.generator = Object3D.toJSON`，含 `ExtrudeGeometry` 等；与参数化刀版并行的演示资产 |
| 3D 资产引用 | UUID 字段 | `models/details.data.gltf = 4adb54ff-8e86-4aaa-846f-e8bf1760844d` | 指向服务端管理的 glTF 类资产 ID（本次未再解包该 UUID 的二进制） |

**可证伪点：** 浏览器进入刀版编辑并不读取 DXF/AI 作为工作格式。AI / PDF / DXF / 3D 样机是页面上的 **导出选项**；运行时编辑链路吃的是 **knife JSON**。

### 7.2 刀版 JSON 形态（摘要）

`/api/v2/project/knife` 响应 `data.layer.traditional`（本例）关键字段：

| 字段 | 观测形态 |
|---|---|
| `cuts` / `bleeds` | `[{mtd:"M"|"L"|..., x, y}, ...]` |
| `folds` | `[{name:"F_FT", x1,y1,x2,y2}, ...]`（本例 22 条） |
| `faces` | `[{name, w,h,x,y, dlist, holes}, ...]`（本例 19 面） |
| `animation` | `{ groups, animations:[{name, rotate, vector, action:"rotate"}, ...] }`（本例 9 步） |
| `sizeArrowData` | 含 `lineName`=`L`/`W`/`H` 与 `lineLength`（与截图 315/202/62 mm 一致） |
| `openParams` | 结构参数（摇盖、开槽、孔数等）——说明刀版相对目录是 **参数化结果**，不是写死的一张静态刀版文件 |

同时存在 `size` / `knifeSize` / `outSize` 等多套尺寸语义；本例 `knifeSize` 为 L=315, W=202, H=62。

### 7.3 目录元数据中的「模板」字段（摘要）

`models/details` 本例要点：

- 身份：`id=1`，`num=150010`，`nameKey=custom-dimensions-flip-top-boxes-mailer-dieline-150010`
- 分类：`cate_info.name=飞机盒`，`code` 侧对应 Aircraft（见 knife/`modeCate`）
- 默认尺寸：length/width/height = 315/202/62
- `modeSetting[]`：空白样机变体（如 `FLUTE` / `WHITE_BOARD`），带 `d3Params`（相机、材质等），供 mockup 空白设定，不是刀线几何本体
- `demoProjectDataUrl`：预烘焙 Three.js 场景 JSON
- 创建项目时客户端还可见 `project_type` / `template_id` / `blankSettingId` / `getType`（3/4/9）等分支（`knifeEffect` 静态代码）

### 7.4 加载顺序（本页观测）

```
nameKey 进入详情页
  → models/details?nameKey=...     （目录）
  → models/preview?id=...          （项目种子 / 图层默认）
  → project/knife?id=...           （参数化刀版几何）
  → modes/category/cal?...         （厚度约束）
  → （可选）CDN demoProject JSON / OSS 预览图 / gltf UUID 资产
```

### 7.5 仍未证实（服务端内部）

| 未知 | 说明 |
|---|---|
| DB 表是否把刀版存成行内 JSON / 二进制 / 另表参数脚本 | 前端只见 API 契约 |
| `Aircraft` 等 `modeCate.code` 背后的生成器实现 | 未见源码 |
| `gltf` UUID 在对象存储上的精确文件格式与路径 | 仅见 ID |
| AI/DXF 导出是服务端现算还是另存衍生文件 | 本次未点导出抓包 |

---

## 8. 若要自研同类能力（架构建议，非抄袭实现）

| 层次 | 建议 |
|---|---|
| 几何权威源 | 后端或独立结构引擎输出「刀版 JSON 契约」（路径、折线、动画） |
| 2D 显示 | SVG 或 Canvas 均可；交互编辑优先 SVG + 标注层 |
| 3D 预览 | Three.js：按折线建父子变换树 + 预烘焙旋转 clip，用 0–1 进度驱动 mixer |
| 开合 UI | 单一进度条映射动画时间即可，不必实时物理仿真 |
| 贴图 | 2D 刀版渲染结果烘焙到各面 UV |

**不宜：** 在前端用启发式「猜」折叠顺序替代结构数据；复杂盒型依赖服务端动画描述更稳。

---

## 9. 证据与局限

### 9.1 已用证据

| ID / 产物 | 说明 |
|---|---|
| `ev_9e23546b1cbe01e5cfdea9e0f2e9dd5d24350a4f581fc3bc511114bac185c35e` | REA web bundle 分析（84 scripts） |
| `ev_7a419d1be9a5be00b2d4e454cd8f0b66c10d27880d9d4d7e687f61e395a5f123` | 浏览器 target 列表 |
| `ev_79134d2c86fca940537fa13275f950af4ecc2731fbb07668965eacaa144853fa` | 详情页 scenario + 网络响应正文（模板相关 API） |
| 静态阅读 | `Dieline`、`pacdora-3d` 的 `tick`/`load`、`ModelCollapse`、`View3d`、SVG `sizeArrowData`、`knifeEffect` 建项分支 |
| CDN 直拉 | `https://cloud.pacdora.com/demoProject/150010.json`（Three.js ObjectLoader 场景） |

响应正文摘要指纹（SHA-256，便于复核，非密钥）：

| 接口 | sha256（body） | 约字节 |
|---|---|---|
| `models/details` | `f755b9520a53d9566bc5f3b08ba80868fda2a5ae3800f21bf6c400530ee37ce9` | 17 KB |
| `models/preview` | `36b6c9a9547d91d9e71ae3808e14c6527ad2ba83202ba1ca6b6abfc377fef4ad` | 2.6 KB |
| `project/knife` | `fad13ff90821382bf16e5dcb2db9e93299cb73f83a1bc411eda62a1c066f65f9` | 33 KB |
| `modes/category/cal` | `86c1c2284cf31cae3181ffb80fafd018c4882343bdb47b65502db588ec6905d8` | 0.2 KB |

### 9.2 局限与未知

| 未知项 | 原因 |
|---|---|
| 服务端如何生成 `cuts/folds/animation` | 仅见客户端消费契约，未见算法源码 |
| 服务端持久化介质（库表 / 对象存储布局） | 仅见 HTTP/CDN 暴露面 |
| `gltf` UUID 对应文件的完整解包 | 本次只证实字段存在 |
| 路由/接口候选的噪声 | REA 静态 endpoint 启发式对 WebGL/Vue 属性易误报；第 7 节接口以抓包正文为准 |
| 导出 DXF/AI 的服务端落盘策略 | 未触发导出流程 |

### 9.3 合规说明

本报告基于 **公开网页前端脚本与公开 API/CDN 响应** 的架构与行为说明，用于技术理解。不附带大段专有源码复刻，也不构成对 Pacdora 产品的商业抄袭方案。

---

## 10. 一句话对照表（给产品 / 研发）

| 截图元素 / 问题 | 一句话 |
|---|---|
| 蓝线 | SVG 割线 `cuts`，色 `#2028b0` |
| 红虚线 | SVG 折线 `folds`，色 `#fa0000` + dash |
| 绿线 | SVG 出血 `bleeds`，色 `#46ba00` |
| 毫米尺寸 | `sizeArrowData` 的 W/L/H 箭头 |
| 3D 纸盒 | Three.js 面片 + 材质贴图 |
| 展开↔闭合 | `ModelCollapse` 0–100 → `group.tick` → AnimationMixer |
| 预设模板存什么 | **不是 DXF 工作副本**；目录 JSON + preview JSON + **参数化 knife JSON** + OSS 预览图 + 可选 CDN 预烘焙 Three.js 场景 |

---

*报告结束。预设模板存储形式已用 REA 网络正文验证；若需继续，可解包 `gltf` UUID 资产或抓一次 AI/DXF 导出链路。*
