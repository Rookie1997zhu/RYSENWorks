# 历史订单清洗计划与执行留底

**文档性质：** 计划 + 执行记录（Batch-1～4 完成后留底）  
**数据源：** `E:\02 ORDER SHEET`  
**关联：** [历史订单资料清洗清单与验收标准_2026.10.30.md](../历史订单资料清洗清单与验收标准_2026.10.30.md) · [README.md](README.md)  
**更新日期：** 2026-10-30（含 Batch-4）  

---

## 1. 目标与范围

### 做

- 离线清洗订单目录：隔离 Office 锁文件、按规则自动点选主报价、按文件夹名定类别、产出清洗总表 CSV  
- 固化客户规则：004/005 不合并、OPTIC 排除、BASKET 暂缓  
- A/B/C/D/X 分册各保留一行（样品 / 模具 / 正式等费用）

### 不做（清洗阶段口径；后续进度见 §6）

- 清洗阶段不改 RYSEN WORKS 业务代码（档案索引入库已另案落地）  
- 清洗阶段不上 OSS、不建估价检索库（现已完成 OSS + PG 元数据索引）  
- 不处理 `008 OPTIC`、`999 BASKET`  
- 不合并 `004 DAONSYS` 与 `005 DAONSYS(중국 소주)`  
- 不要求人工逐单核对（改为文件名 + xlsx 内单号自动判定）  
- 本轮仍不做单元格级 BOM/报价抽取与 Admin Chatbot

---

## 2. 已锁定业务规则

| 项 | 决定 | 执行口径 |
|---|---|---|
| 004 / 005 | 不合并 | 独立 `customer_folder`；跨客户可相似参考，归档身份分开 |
| 008 OPTIC | 排除估价 | 不进总表合格批次、不上 OSS、不进 AI 检索 |
| 999 BASKET | 本阶段暂缓 | `deferred`；完成率分母不含 |
| 加成 / 汇率 | 后台手填（另案） | 清洗侧只打 `category` 标签 |
| 运费等附加费 | 不进第一版自动计价 | — |
| 跨客户相似参考 | 允许 | 对外脱敏；记审计（系统侧） |
| 200GB 流程 | 先清洗再 OSS | 本源实测约 92GB / 3.1 万文件 |

### 客户对照与批次

| 顶层目录 | 状态 | 批次 |
|---|---|---|
| 001 HELLOMISTERLEE | 纳入 | Batch-1（2025）、Batch-2（其余年份）**已完成** |
| 002 SI LIGHTING | 纳入 | Batch-3 **已完成** |
| 003 UNION(최실용) | 纳入 | Batch-4 **已完成**（跳过杂目录） |
| 004 DAONSYS | 纳入（独立） | Batch-4 **已完成** |
| 005 DAONSYS(중국 소주) | 纳入（独立） | Batch-4 **已完成**（与 004 分列） |
| 006 DDREAM | 纳入 | Batch-4 **已完成**（flat 根目录扫 RY-） |
| 000 CONNECTED | 纳入 | Batch-4 **已完成** |
| 007 SSWEDO | 纳入 | Batch-4 已跑（2026 无 RY- 订单夹，0 行） |
| 008 OPTIC | 排除 | 不清洗 |
| 999 BASKET | 暂缓 | 不清洗 |

---

## 3. 自动判定规则（执行口径）

脚本：`auto_clean_batches.py`（Batch-1 亦可 `auto_batch1.py` 历史入口）

1. **主报价**  
   - 扫描订单夹内 `.xlsx/.xls/.pdf`（忽略 `~$*`）  
   - 文件名含本分册完整单号权重最高；同组词干（A/B/C/D）次之  
   - 出现其他单号重罚；`QUOTATION`/`견적`/`报价` 加分；BOM/발주 减分  
   - 对高分 xlsx 轻量读取内容中的 `RY-…` 做加减分  
   - 取最高分；无合适文件则主报价留空并记 notes  

2. **`category`（文件夹名）**  
   - MOLD → `mold`；SAMPLE → `sample`；PCB/PCBA → `pcb`；PVC → `pvc_outsource`；否则 `normal_bom`  

3. **锁文件**  
   - 移至 `E:\02 ORDER SHEET\_LOCK_FILES_QUARANTINE\{客户}\{年份}\…`  

4. **OSS**  
   - 本阶段一律 `oss_ready=N`；zip 默认 `skip_upload`  

---

## 4. 执行记录（Batch-1～4，2026-10-30）

### 4.1 汇总

| 批次 | 范围 | 行数 | 无主报价 | 新隔离锁文件 | 总表文件 |
|---|---|---:|---:|---:|---|
| Batch-1 | HM 2025 | 251 | 2 | 304（该年） | `batch1_hellomisterlee_2025.csv` |
| Batch-2 | HM 2017–2024、2026 | 857 | 16 | 1367 | `batch2_hellomisterlee_other_years.csv` |
| Batch-3 | SI LIGHTING 2017–2026 | 207 | 13 | 135 | `batch3_si_lighting.csv` |
| Batch-4 | CONNECTED / UNION / 004 / 005 / DDREAM / SSWEDO | 116 | 5 | 389 | `batch4_other_customers.csv` |
| **合计** | | **1431** | **36** | **2195+** | 另有各批 `*_candidates.csv` |

#### Batch-4 分客户

| customer_folder | 行数 |
|---|---:|
| 004 DAONSYS | 72 |
| 003 UNION(최실용) | 28 |
| 005 DAONSYS(중국 소주) | 8 |
| 006 DDREAM | 6 |
| 000 CONNECTED | 2 |
| 007 SSWEDO | 0（2026 下无 RY- 订单夹） |

004 与 005 **分列**；无 OPTIC / BASKET 行。DDREAM 使用 `layout=flat`。

### 4.2 类别分布

| 批次 | normal_bom | sample | mold | pcb | pvc_outsource |
|---|---:|---:|---:|---:|---:|
| Batch-1 | 187 | 40 | 16 | 8 | 0 |
| Batch-2 | 647 | 104 | 51 | 46 | 9 |
| Batch-3 | 197 | 7 | 2 | 1 | 0 |
| Batch-4 | 90 | 14 | 10 | 2 | 0 |

### 4.3 过程要点

- 初版曾规划「人工核对 CSV」；业务要求改为**全自动按文件名/内容判定**，已落实。  
- A/B/C/D 分册含义写入清洗清单 §2.3.1：不合并行；按费用类型打标。  
- Batch-4：多客户配置 + flat（DDREAM）+ `skip_dirs`（UNION/SSWEDO 杂目录）。  
- 源盘订单业务文件内容未改；仅移动 `~$*` 锁文件到隔离目录。  

### 4.4 重跑命令

```text
python docs/archive-cleaning/auto_clean_batches.py batch1
python docs/archive-cleaning/auto_clean_batches.py batch2 batch3
python docs/archive-cleaning/auto_clean_batches.py batch4
```

---

## 5. 风险与缓解（仍适用）

| 风险 | 缓解 |
|---|---|
| 分册互拷 / 跨单号报价文件 | 精确单号加权 + 外单号重罚 + xlsx 内单号校验 |
| 004/005 串户 | 总表强制分列 `customer_folder`（Batch-4 已验证 72+8） |
| OPTIC 误入 | 批次配置不含 008 |
| 空主报价 | notes 标明；不阻断总表行存在 |
| 源盘误操作 | 锁文件隔离可回溯；业务文件未改名删除 |
| SSWEDO 0 行 | 目录存在但无 `RY-` 夹；属数据现状，非漏扫杂目录 |

---

## 6. 验收对照（Batch-1～4）

| 标准 | 状态 |
|---|---|
| 清洗清单已写明 004/005 分列、OPTIC 排除、BASKET 暂缓 | 已完成 |
| Batch-1～4 范围不含 OPTIC、BASKET | 已完成 |
| 总表 `oss_ready` 全部为 N | 已完成（清洗阶段）；上传后多数已回写为 Y |
| 自动总表已产出并可重跑 | 已完成 |
| Batch-4 004/005 分列、DDREAM flat | 已完成 |
| OSS 上传（`archive/` + manifest） | **已完成**（约 2.3 万对象；工具与副本在 `D:\clean data`） |
| PostgreSQL 档案索引（`apps.archive`） | **已实现**（导入命令 + `/archive` 管理端检索预览；深度抽取未做） |

`oss_ready` 核对（2026-11-02）：Batch1/3/4 全 Y；Batch2 为 855 Y / 2 N（空主报价保留行）。

---

## 7. 建议的后续

1. 抽检空主报价（含 Batch-2 两行 `oss_ready=N`）是否需补文件或标「仅归档」  
2. Stage A2（已完成 1A+2A）：`primary_quote` `.xlsx` → `HistoricalQuote`（rules_v1，Console 审核）；成本表 / PDF / `.xls` / LLM 另立项  
3. Stage C（已完成）：智能报价台 + PricingRule/汇率快照/公式 QuoteDraft  
4. Stage D（已完成 1A+2B）：关键词召回 + Gemini/降级 AI 建议价  
5. A+B（开发环境已落地）：报价审核台 + 召回质量门（Proforma 有价入选；Order Sheet 噪声 reject）；向量 / 主报价点选拆分 / Kakao 另立项  
6. BASKET / OPTIC 仍按原拍板不处理（除非业务改口）  

---

*本文件为 Batch-1～4 清洗留底，并追加 OSS / PG 索引进度；不替代业务方案 V6.4 HTML。*
