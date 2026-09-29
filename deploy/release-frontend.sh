#!/bin/sh
# Frontend release. Run from any directory; workdir is the repo root.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
cd "$ROOT"

log() {
  printf '%s\n' "$*"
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

log "build frontend"
if ! docker compose build frontend; then
  log "RELEASE_ERROR=RELEASE_BUILD_FAILED"
  exit 1
fi

log "start frontend"
if ! docker compose up -d frontend; then
  log "RELEASE_ERROR=RELEASE_UP_FAILED"
  exit 1
fi

if ! wait_healthy frontend 120; then
  log "RELEASE_ERROR=RELEASE_HEALTH_TIMEOUT"
  exit 1
fi

log "frontend release succeeded"
