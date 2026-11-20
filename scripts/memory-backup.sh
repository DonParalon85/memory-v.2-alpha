#!/bin/sh
# Memory v2 — SQLite backup with rotation.
set -u

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ROOT=${MEMORY_HOME:-$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)}
SRC=${MEMORY_DB:-$ROOT/data/memory_v2.db}
PY=${PYTHON:-python3}
DST_DIR=${MEMORY_BACKUP_DIR:-$ROOT/backups}
KEEP=${MEMORY_BACKUP_KEEP:-14}
LOG="$DST_DIR/backup.log"

mkdir -p "$DST_DIR" || exit 1

{
    echo "=== $(date '+%Y-%m-%d %H:%M:%S') backup start ==="

    if [ ! -f "$SRC" ]; then
        echo "ERROR: source not found: $SRC"
        exit 1
    fi

    STAMP=$(date +%Y%m%d-%H%M%S)
    DST="$DST_DIR/memory_v2-$STAMP.db"

    "$PY" - "$SRC" "$DST" <<'PY'
import sqlite3
import sys

src = sqlite3.connect(sys.argv[1], timeout=15)
dst = sqlite3.connect(sys.argv[2])
src.backup(dst)
dst.close()
src.close()
print("copied to", sys.argv[2])
PY

    "$PY" - "$DST" <<'PY'
import sqlite3
import sys

db = sqlite3.connect("file:" + sys.argv[1] + "?mode=ro", uri=True)
integrity = db.execute("pragma integrity_check").fetchone()[0]
projects = db.execute("select count(*) from projects").fetchone()[0]
memories = db.execute("select count(*) from memories").fetchone()[0]
print("integrity:", integrity, "projects:", projects, "memories:", memories)
if integrity != "ok":
    sys.exit(2)
PY

    RC=$?
    if [ "$RC" -ne 0 ]; then
        echo "ERROR: verification failed, keeping copy for inspection: $DST"
        exit "$RC"
    fi

    ls -1t "$DST_DIR"/memory_v2-*.db 2>/dev/null | tail -n +$((KEEP + 1)) | while read -r old; do
        rm -f "$old" && echo "rotated out: $old"
    done

    echo "files kept: $(ls -1 "$DST_DIR"/memory_v2-*.db 2>/dev/null | wc -l)"
    echo "=== $(date '+%Y-%m-%d %H:%M:%S') backup ok ==="
} >> "$LOG" 2>&1

tail -n 12 "$LOG"
