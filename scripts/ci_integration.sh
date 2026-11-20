#!/bin/sh
# Integration test used by GitHub Actions and locally.
# Requires: Python env with api/requirements.txt and mcp/requirements.txt.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"

PORT=${CI_PORT:-8002}
LOG=${CI_LOG:-"$ROOT/data/ci-api.log"}
mkdir -p "$ROOT/data"

export MEMORY_DB=${MEMORY_DB:-"$ROOT/data/ci.db"}
python api/init_db.py

MEMORY_API_TOKEN= python -m uvicorn app_v2:app \
    --app-dir api --host 127.0.0.1 --port "$PORT" > "$LOG" 2>&1 &
API_PID=$!
trap 'kill "$API_PID" 2>/dev/null || true' EXIT INT TERM

i=0
while [ "$i" -lt 30 ]; do
    if python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:$PORT/health', timeout=1)" 2>/dev/null; then
        break
    fi
    i=$((i + 1))
    sleep 1
done

if ! python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:$PORT/health', timeout=3)" 2>/dev/null; then
    echo "API did not become healthy; log:"
    tail -n 80 "$LOG" || true
    exit 1
fi

python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:$PORT/health', timeout=3).read().decode())"

MEMORY_API="http://127.0.0.1:$PORT" python examples/seed_demo.py
MEMORY_API="http://127.0.0.1:$PORT" python mcp/test_server.py
MEMORY_API="http://127.0.0.1:$PORT" MEMORY_BACKUP_DIR="$ROOT/data/backups" python tests/test_edit_integrity.py
