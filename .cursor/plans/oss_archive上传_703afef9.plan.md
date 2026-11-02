---
name: OSS archive上传
overview: 将 E:/clean data/orders 已整理订单资料上传到同桶 rysenworks-erp-media 的 archive/ 前缀；产出映射表并回写 oss_ready，不改源盘与 ERP 业务代码。
todos:
  - id: write-upload-script
    content: 新增 upload_archive_to_oss.py：archive/ Key、分片、manifest 断点、dry-run/limit/retry
    status: completed
  - id: pilot-then-full
    content: 环境变量凭证先 --limit 20 试点，再全量上传 orders/
    status: in_progress
  - id: backfill-oss-ready
    content: 回写 batch1-4 CSV 的 oss_ready=Y，并更新 PLAN/README/清洗清单留底
    status: pending
isProject: false
---

# 历史档案 OSS 上传方案（同桶 + archive/）

## 目标与范围

**做**

- 上传源：`E:/clean data/orders/`（已去锁文件与冗余 zip；Batch-1～4，含 DDREAM）
- 目标桶：`rysenworks-erp-media`（香港，与现网媒体同桶）
- Key：`archive/` + 相对路径，例如 `archive/001 HELLOMISTERLEE/2025/RY-.../quote.xlsx`
- 映射表：`original_path` / `oss_key` / `sha256` / `size` / `status`（pending|uploaded|failed）
- 断点续传与重试；大于约 20MB 走分片上传
- 订单夹内文件全部成功后，回写对应 batch CSV 的 `oss_ready=Y`
- 更新 archive-cleaning 的 PLAN、README 与清洗清单执行留底

**不做**

- 不上传 `packages/*.zip`
- 不修改 `E:/02 ORDER SHEET` 原件
- 不改 ERP 业务代码 / 不做 PostgreSQL 估价索引入库
- 不上 OPTIC / BASKET；密钥只走环境变量，不写入仓库

## 凭证

复用现网约定（[docs/cdn-oss-setup.md](docs/cdn-oss-setup.md)、`.env.production`）：

- `OSS_BUCKET=rysenworks-erp-media`
- `OSS_ENDPOINT=oss-cn-hongkong.aliyuncs.com`
- 另需 `OSS_ACCESS_KEY_ID` / `OSS_ACCESS_KEY_SECRET`

脚本只读进程环境变量；执行前在本机加载 production 侧密钥。本地开发用 `.env` 可继续留空。

## 实现步骤

1. 新增 [docs/archive-cleaning/upload_archive_to_oss.py](docs/archive-cleaning/upload_archive_to_oss.py)：扫 `orders/`，写 `E:/clean data/index/oss_upload_manifest.csv`；CLI 支持 `--dry-run`、`--limit N`、`--retry-failed`。
2. 先 `--limit 20` 试点，确认桶内出现 `archive/` 对象；再全量上传，日志写 `E:/clean data/oss_upload_log.txt`。
3. 按订单夹聚合成功状态，回写 batch1～4 CSV 的 `oss_ready`。
4. 文档留底：桶名、前缀、映射表路径、成功/失败数。

```mermaid
flowchart LR
  orders[clean_data_orders]
  script[upload_archive_to_oss]
  bucket[rysenworks_erp_media_archive]
  manifest[oss_upload_manifest]
  csvs[batch_csv_oss_ready]
  orders --> script
  script --> bucket
  script --> manifest
  script --> csvs
```

## 风险与缓解

- 密钥误入仓库：只读环境变量，不改 git 跟踪文件中的密钥
- 与现网媒体冲突：固定 `archive/` 前缀隔离
- 中断/长路径：manifest 断点跳过已传；失败可 `--retry-failed`
- 误传大包：脚本只扫 `orders/`，不扫 `packages/`

## 验收标准

- 控制台可见 `archive/` 下对象
- manifest 成功行含 `oss_key` 与 `sha256`；重跑不重复上传已成功文件
- 完整上传的订单在 batch CSV 中为 `oss_ready=Y`
- 本地 `orders/` 与源盘仍在；PLAN/README 已记结果

## 建议的下一步

确认后实现：写脚本 → 试点 → 全量 → 留底。
