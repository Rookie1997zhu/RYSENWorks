FROM postgres:15

# Docker Hub 上的 pgvector/pgvector:pg15 在本机拉取时层校验失败。
# postgres:15 已带 PGDG 源，直接安装同版本扩展，构建结果仍标记为该镜像名。
RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-15-pgvector \
    && rm -rf /var/lib/apt/lists/*
