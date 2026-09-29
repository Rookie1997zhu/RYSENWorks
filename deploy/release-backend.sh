#!/bin/sh
# Backend release: tag rollback, build, migrate when needed, health check, roll back the image on failure.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
cd "$ROOT"

log() {
  printf '%s\n' "$*"
}

project=$(docker compose config 2>/dev/null | awk '/^name:/{print $2; exit}')
if [ -z "${project}" ]; then
  project=erp
fi

read_env() {
  key=$1
  fallback=$2
  line=$(grep -E "^${key}=" .env 2>/dev/null | head -n 1 || true)
  val=${line#*=}
  val=$(printf '%s' "$val" | tr -d '\r')
  val=$(printf '%s' "$val" | sed 's/^["'\'']//; s/["'\'']$//')
  if [ -z "$val" ]; then
    printf '%s' "$fallback"
  else
    printf '%s' "$val"
  fi
}

service_image() {
  docker inspect --format '{{.Config.Image}}' "$1" 2>/dev/null || true
}

backend_image=$(service_image erp-backend)
worker_image=$(service_image erp-worker)
scheduler_image=$(service_image erp-scheduler)

save_rollback() {
  service=$1
  id=$(docker compose images -q "$service" 2>/dev/null | awk 'NR==1{print; exit}' || true)
  if [ -n "$id" ]; then
    docker tag "$id" "${project}-${service}:rollback"
    log "tagged ${project}-${service}:rollback"
  fi
}

restore_image() {
  service=$1
  image=$2
  if [ -z "$image" ]; then
    return 0
  fi
  if docker image inspect "${project}-${service}:rollback" >/dev/null 2>&1; then
    docker tag "${project}-${service}:rollback" "$image" || log "failed to retag ${image}"
    log "restored ${image}"
  fi
}

restore_all() {
  restore_image backend "$backend_image"
  restore_image worker "$worker_image"
  restore_image scheduler "$scheduler_image"
}

wait_healthy() {
  service=$1
  seconds=$2
  end=$(( $(date +%s) + seconds ))
  while [ "$(date +%s)" -lt "$end" ]; do
    cid=$(docker compose ps -q "$service" | head -n 1)
    if [ -n "$cid" ]; then
      status=$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$cid" 2>/dev/null || printf '%s' "missing")
      if [ "$status" = "healthy" ]; then
        log "${service} healthy"
        return 0
      fi
    fi
    sleep 3
  done
  log "${service} health check timed out"
  return 1
}

prune_backups() {
  find backups -maxdepth 1 -name 'pre-release-*.dump' -printf '%T@ %p\n' 2>/dev/null \
    | sort -nr \
    | awk 'NR>10 {print $2}' \
    | while IFS= read -r old; do
        rm -f "$old"
        log "removed old backup ${old}"
      done
}

fail_release() {
  code=$1
  log "RELEASE_ERROR=${code}"
  restore_all
  if [ "${migrated:-0}" = "1" ]; then
    log "database restore (manual): docker compose exec -T db pg_restore -U ${db_user} -d ${db_name} --clean --if-exists < ${backup_file}"
  fi
  if [ "${started_new:-0}" = "1" ]; then
    docker compose up -d --no-build backend worker scheduler || true
  fi
  exit 1
}

db_user=$(read_env DB_USER erp_user)
db_name=$(read_env DB_NAME erp)
migrated=0
started_new=0
backup_file=""

log "step 1 tag current images for rollback"
save_rollback backend
save_rollback worker
save_rollback scheduler

log "step 2 build backend worker scheduler"
if ! docker compose build backend worker scheduler; then
  fail_release RELEASE_BUILD_FAILED
fi

log "step 3 check migrations"
pending=0
if docker compose run --rm --no-deps --entrypoint python backend manage.py migrate --check; then
  log "无待执行迁移"
else
  pending=1
  plan=$(docker compose run --rm --no-deps --entrypoint python backend manage.py showmigrations --plan 2>&1 || true)
  printf '%s\n' "$plan"
  names=$(printf '%s\n' "$plan" | sed -n 's/^\[ \][[:space:]]*//p' | paste -sd, -)
  log "RELEASE_MIGRATIONS=${names}"
fi

if [ "$pending" = "1" ]; then
  log "step 4 backup database then migrate (values of DB_USER and DB_NAME come from .env; password is not printed)"
  mkdir -p backups
  stamp=$(date +%Y%m%d-%H%M%S)
  backup_file="backups/pre-release-${stamp}.dump"
  if ! docker compose exec -T db pg_dump -Fc -U "$db_user" "$db_name" > "$backup_file"; then
    rm -f "$backup_file"
    fail_release RELEASE_BACKUP_FAILED
  fi
  if [ ! -s "$backup_file" ]; then
    rm -f "$backup_file"
    fail_release RELEASE_BACKUP_FAILED
  fi
  log "RELEASE_BACKUP=${backup_file}"
  prune_backups
  if ! docker compose run --rm --no-deps --entrypoint python backend manage.py migrate --noinput; then
    migrated=1
    fail_release RELEASE_MIGRATE_FAILED
  fi
  migrated=1
else
  log "step 4 skipped, no pending migrations"
fi

log "step 5 start backend worker scheduler"
started_new=1
if ! docker compose up -d backend worker scheduler; then
  fail_release RELEASE_UP_FAILED
fi
if ! wait_healthy backend 180; then
  fail_release RELEASE_HEALTH_TIMEOUT
fi

log "backend release succeeded"
