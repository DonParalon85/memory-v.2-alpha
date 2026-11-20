#!/bin/sh
set -eu

python /app/init_db.py

exec uvicorn app_v2:app \
    --host "${MEMORY_HOST:-0.0.0.0}" \
    --port "${MEMORY_PORT:-8002}"
