#!/usr/bin/env bash
# Memory v2 - Linux uninstaller (optional export of projects to .txt).
#
#   bash uninstall.sh                    # export prompt, then remove service/code
#   bash uninstall.sh --remove-data      # also delete the data directory
#   MEMORY_EXPORT_PROJECTS=all|none|1,2  # skip the prompt
#   MEMORY_EXPORT=skip                   # remove without export
#
set -euo pipefail

INSTALL_DIR="${MEMORY_INSTALL_DIR:-$HOME/.local/share/memoryv2}"
PORT="${MEMORY_PORT:-8002}"
EXPORT_SELECTION="${MEMORY_EXPORT_PROJECTS:-}"
EXPORT_DIR="${MEMORY_EXPORT_DIR:-$HOME/MemoryV2-Export-$(date +%Y%m%d-%H%M)}"

if [ -f "$INSTALL_DIR/.env" ]; then
    PORT="$(grep -E '^MEMORY_PORT=' "$INSTALL_DIR/.env" | head -n1 | cut -d= -f2 | tr -d '[:space:]')"
fi

api_ok() {
    "$INSTALL_DIR/.venv/bin/python" -c \
        "import urllib.request; urllib.request.urlopen('http://127.0.0.1:$PORT/health', timeout=2)" \
        >/dev/null 2>&1
}

echo "Удаление Memory v2 из $INSTALL_DIR (порт $PORT)"

if [ "${MEMORY_EXPORT:-export}" != "skip" ]; then
    if ! api_ok; then
        echo "API не отвечает — пробую запустить службу memory-v2"
        systemctl --user start memory-v2.service >/dev/null 2>&1 || true
        for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
            api_ok && break
            sleep 0.7
        done
    fi

    if ! api_ok; then
        echo "Не удалось подключиться к API. Для удаления без экспорта: MEMORY_EXPORT=skip bash uninstall.sh" >&2
        exit 1
    fi

    MEMORY_EXPORT_PROJECTS="$EXPORT_SELECTION" "$INSTALL_DIR/.venv/bin/python" - "$PORT" "$EXPORT_DIR" <<'PY'
import json
import os
import re
import sys
import urllib.request

port, target = sys.argv[1], sys.argv[2]
api = f"http://127.0.0.1:{port}"

data = json.load(urllib.request.urlopen(api + "/projects", timeout=10))
projects = data.get("projects", [])
if not projects:
    print("Проектов нет — экспорт пропущен.")
    raise SystemExit(0)

print("Доступные проекты:")
for project in projects:
    print(f"  [{project['id']}] {project['name']}")

raw = (os.environ.get("MEMORY_EXPORT_PROJECTS") or "").strip().lower()
if not raw:
    try:
        raw = input("Номера проектов через запятую (all — все, none — пропустить) [all]: ").strip().lower()
    except EOFError:
        raw = "all"

if raw in ("none", "no", "n"):
    print("Экспорт пропущен.")
    raise SystemExit(0)

if raw in ("", "all", "yes", "y"):
    chosen = projects
else:
    ids = {int(part) for part in re.split(r"[, ]+", raw) if part.isdigit()}
    chosen = [project for project in projects if project["id"] in ids]

os.makedirs(target, exist_ok=True)
for project in chosen:
    safe = re.sub(r'[\\/:*?"<>|]+', "_", project["name"]).strip() or f"project-{project['id']}"
    payload = urllib.request.urlopen(
        f"{api}/projects/{project['id']}/export.txt", timeout=60
    ).read()
    path = os.path.join(target, safe + ".txt")
    with open(path, "wb") as handle:
        handle.write(payload)
    print("  сохранён:", path)

print("Экспортировано проектов:", len(chosen))
print("Папка:", target)
PY
else
    echo "Экспорт отключён (MEMORY_EXPORT=skip)."
fi

if command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
    systemctl --user disable --now memory-v2.service >/dev/null 2>&1 || true
    rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/memory-v2.service"
    systemctl --user daemon-reload >/dev/null 2>&1 || true
    echo "Служба systemd удалена"
fi

if [ -f "$INSTALL_DIR/memory-v2.pid" ]; then
    kill "$(cat "$INSTALL_DIR/memory-v2.pid")" 2>/dev/null || true
    rm -f "$INSTALL_DIR/memory-v2.pid"
fi

if [ "${1:-}" = "--remove-data" ]; then
    rm -rf "$INSTALL_DIR"
    echo "Каталог удалён: $INSTALL_DIR"
else
    echo "Файлы оставлены: $INSTALL_DIR"
    echo "Для полного удаления: bash uninstall.sh --remove-data"
fi
