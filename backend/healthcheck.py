"""容器健康检查探针。

backend / worker 镜像里只有 python（无 curl、wget、pgrep），所以健康检查用脚本实现。
以退出码表达结果：0 健康，1 不健康。

用法：
    python healthcheck.py web        # 探测 gunicorn 的 /api/health/
    python healthcheck.py worker     # 探测 RQ worker 心跳
    python healthcheck.py scheduler  # 探测 Django 与数据库可用
"""

import os
import sys
import urllib.request

HEALTH_URL = os.getenv("HEALTHCHECK_URL", "http://127.0.0.1:8000/api/health/")
HTTP_TIMEOUT = 5

# RQ 空闲 worker 按 worker_ttl（默认 420s）刷新心跳，阈值必须显著大于该值，
# 否则空闲期会被误判为不健康
WORKER_HEARTBEAT_MAX_AGE = int(os.getenv("HEALTHCHECK_WORKER_MAX_AGE", "600"))


def checkWeb() -> None:
    with urllib.request.urlopen(HEALTH_URL, timeout=HTTP_TIMEOUT) as resp:
        if resp.status != 200:
            raise RuntimeError(f"health endpoint returned {resp.status}")


def checkWorker() -> None:
    import django

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    django.setup()

    from datetime import datetime, timezone

    import django_rq
    from rq import Worker

    connection = django_rq.get_connection("pdf")
    connection.ping()

    workers = Worker.all(connection=connection)
    if not workers:
        raise RuntimeError("no RQ worker registered")

    now = datetime.now(timezone.utc)
    ages = []
    for worker in workers:
        heartbeat = worker.last_heartbeat
        if heartbeat is None:
            continue
        if heartbeat.tzinfo is None:
            heartbeat = heartbeat.replace(tzinfo=timezone.utc)
        ages.append((now - heartbeat).total_seconds())

    if not ages:
        raise RuntimeError("RQ workers have no heartbeat")
    if min(ages) > WORKER_HEARTBEAT_MAX_AGE:
        raise RuntimeError(f"RQ worker heartbeat stale by {min(ages):.0f}s")


def checkScheduler() -> None:
    """只能证明容器内 Django 与数据库可用，不能证明调度循环还在转。

    run_daily_scheduler 是 while True + time.sleep 的常驻循环，异常在循环内被捕获后继续，
    没有对外暴露心跳。进程真正退出的情况由 compose 的 restart: unless-stopped 覆盖。
    要真正探到调度状态，需让该命令每轮写一个心跳键，属业务代码改动，不在本次范围。
    """
    import django

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    django.setup()

    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        if cursor.fetchone() != (1,):
            raise RuntimeError("database probe returned unexpected result")


CHECKS = {"web": checkWeb, "worker": checkWorker, "scheduler": checkScheduler}


def main() -> int:
    target = sys.argv[1] if len(sys.argv) > 1 else "web"
    check = CHECKS.get(target)
    if check is None:
        print(f"unknown check target: {target}", file=sys.stderr)
        return 1
    try:
        check()
    except Exception as exc:
        print(f"healthcheck {target} failed: {exc}", file=sys.stderr)
        return 1
    print(f"healthcheck {target} ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
