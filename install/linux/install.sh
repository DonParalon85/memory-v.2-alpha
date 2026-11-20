#!/bin/sh
# Memory v2 — Linux installer.
# Docker is preferred; without Docker it falls back to a local venv.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
cd "$ROOT"

[ -f .env ] || cp .env.example .env
mkdir -p data

if command -v docker >/dev/null 2>&1; then
    docker compose up -d --build
    echo "Memory v2: http://127.0.0.1:${MEMORY_PORT:-8002}/docs"
    exit 0
fi

python3 -m venv .venv
. .venv/bin/activate
pip install -r api/requirements.txt
MEMORY_DB="$ROOT/data/memory_v2.db" python api/init_db.py
MEMORY_DB="$ROOT/data/memory_v2.db" \
    uvicorn app_v2:app --app-dir api --host 127.0.0.1 --port "${MEMORY_PORT:-8002}"
