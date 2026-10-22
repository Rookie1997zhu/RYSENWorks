#!/bin/sh
set -e

python manage.py migrate --noinput

if [ -n "${HS_VECTOR_DB_HOST}" ]; then
  python manage.py migrate --database=hs_vector --noinput
fi

if [ "${SEED_DEMO:-0}" = "1" ]; then
  python manage.py seed_demo
fi

python manage.py collectstatic --noinput

WORKERS="${GUNICORN_WORKERS:-2}"
THREADS="${GUNICORN_THREADS:-4}"
TIMEOUT="${GUNICORN_TIMEOUT:-600}"
MAX_REQUESTS="${GUNICORN_MAX_REQUESTS:-1000}"
MAX_REQUESTS_JITTER="${GUNICORN_MAX_REQUESTS_JITTER:-100}"

exec gunicorn config.wsgi:application \
  --bind 0.0.0.0:8000 \
  --workers "${WORKERS}" \
  --worker-class gthread \
  --threads "${THREADS}" \
  --timeout "${TIMEOUT}" \
  --graceful-timeout 30 \
  --keep-alive 5 \
  --max-requests "${MAX_REQUESTS}" \
  --max-requests-jitter "${MAX_REQUESTS_JITTER}" \
  --access-logfile -
