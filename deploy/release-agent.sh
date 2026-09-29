#!/bin/sh
# Host-side release agent. Polls pending jobs and runs the fixed release scripts.
# Working directory is the repository root (the directory that contains docker-compose.yml).

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
cd "$ROOT"
mkdir -p logs/release

log_note() {
  printf '%s\n' "$*" >&2
}

claim_job() {
  docker compose exec -T backend python manage.py release_agent_claim 2>/dev/null || true
}

send_report() {
  status=$1
  tries=$2
  err=$3
  mig=$4
  backup=$5
  attempt=0
  while [ "$attempt" -lt "$tries" ]; do
    set -- docker compose exec -T backend python manage.py release_agent_report --job "$job_id" --status "$status"
    if [ -n "$err" ]; then
      set -- "$@" --error-code "$err"
    fi
    if [ -n "$mig" ]; then
      set -- "$@" --migrations "$mig"
    fi
    if [ -n "$backup" ]; then
      set -- "$@" --backup-file "$backup"
    fi
    if [ -f "$log_file" ]; then
      start=$((offset + 1))
      if tail -c +"$start" "$log_file" | "$@"; then
        offset=$(wc -c < "$log_file" | tr -d ' ')
        return 0
      fi
    else
      if printf '' | "$@"; then
        return 0
      fi
    fi
    attempt=$((attempt + 1))
    if [ "$tries" -le 1 ]; then
      return 1
    fi
    sleep 10
  done
  return 1
}

last_stats=0
publish_stats() {
  now=$(date +%s)
  if [ $((now - last_stats)) -lt 60 ]; then
    return 0
  fi
  last_stats=$now
  stats=$(docker stats --no-stream --format '{{json .}}' 2>/dev/null || true)
  if [ -n "$stats" ]; then
    printf '%s\n' "$stats" | docker compose exec -T backend python manage.py release_agent_metrics >/dev/null || true
  fi
}

run_script() {
  script=$1
  sh "$script" >> "$log_file" 2>&1 &
  pid=$!
  while kill -0 "$pid" 2>/dev/null; do
    sleep 5
    publish_stats
    send_report running 1 "" "" "" || true
  done
  wait "$pid"
}

log_note "release agent watching ${ROOT}"

while true; do
  publish_stats
  json=$(claim_job)
  json=$(printf '%s' "$json" | tr -d '\r' | sed '/^[[:space:]]*$/d')
  if [ -z "$json" ]; then
    sleep 10
    continue
  fi

  job_id=$(printf '%s' "$json" | sed -n 's/.*"id": *\([0-9][0-9]*\).*/\1/p')
  target=$(printf '%s' "$json" | sed -n 's/.*"target": *"\([a-z][a-z]*\)".*/\1/p')
  if [ -z "$job_id" ] || [ -z "$target" ]; then
    log_note "unrecognized claim output: ${json}"
    sleep 10
    continue
  fi

  log_file="${ROOT}/logs/release/${job_id}.log"
  : > "$log_file"
  offset=0
  code=0
  case "$target" in
    frontend)
      run_script "${ROOT}/deploy/release-frontend.sh" || code=$?
      ;;
    backend)
      run_script "${ROOT}/deploy/release-backend.sh" || code=$?
      ;;
    all)
      run_script "${ROOT}/deploy/release-frontend.sh" || code=$?
      if [ "$code" -eq 0 ]; then
        run_script "${ROOT}/deploy/release-backend.sh" || code=$?
      fi
      ;;
    *)
      printf '%s\n' "RELEASE_ERROR=RELEASE_TARGET_INVALID" >> "$log_file"
      code=1
      ;;
  esac

  err=""
  mig=""
  backup=""
  if [ -f "$log_file" ]; then
    err=$(grep '^RELEASE_ERROR=' "$log_file" | tail -n 1 | cut -d= -f2- || true)
    mig=$(grep '^RELEASE_MIGRATIONS=' "$log_file" | tail -n 1 | cut -d= -f2- || true)
    backup=$(grep '^RELEASE_BACKUP=' "$log_file" | tail -n 1 | cut -d= -f2- || true)
  fi
  if [ "$code" -eq 0 ]; then
    status=succeeded
    err=""
  else
    status=failed
    if [ -z "$err" ]; then
      err=RELEASE_SCRIPT_FAILED
    fi
  fi
  if ! send_report "$status" 30 "$err" "$mig" "$backup"; then
    log_note "failed to report job ${job_id}; log kept at ${log_file}"
  fi
done
