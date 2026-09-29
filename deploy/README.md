# 发布脚本

在项目根目录执行（本仓库开发机或生产机 `/root/easy ERP`）。脚本自己会切到 `docker-compose.yml` 所在目录。

| 步骤 | release-frontend | release-backend |
| --- | --- | --- |
| 1 | `docker compose build frontend` | 给 backend / worker / scheduler 当前镜像打 `<project>-<service>:rollback` |
| 2 | `docker compose up -d frontend` | `docker compose build backend worker scheduler` |
| 3 | 等待 frontend healthy，最多 120 秒 | `migrate --check`；有待执行迁移时列出 `[ ]` 项 |
| 4 |  | 仅在有迁移时：`pg_dump` 到 `backups/pre-release-*.dump`，再 `migrate`。备份失败则不迁移 |
| 5 |  | `docker compose up -d backend worker scheduler`，等待 backend healthy，最多 180 秒 |
| 6 |  | 失败时把 rollback 标签打回原镜像名，并以 `--no-build` 重新启动。已迁移时只打印 `pg_restore` 命令，不自动执行 |

Windows 用 `.ps1`，Linux 用 `.sh`。发布代理：

```powershell
powershell -File deploy\release-agent.ps1
```

```bash
bash deploy/release-agent.sh
```

Linux 也可以安装 `deploy/erp-release-agent.service`（工作目录已写成 `/root/easy ERP`）。

日志标记（代理据此回写任务，两套脚本相同）：

- `无待执行迁移`
- `RELEASE_MIGRATIONS=app.0001_name,app.0002_name`
- `RELEASE_BACKUP=backups/pre-release-时间.dump`
- `RELEASE_ERROR=RELEASE_BACKUP_FAILED` 等失败码

`pre-release-*.dump` 只保留最近 10 份。数据库密码不会写入日志。
