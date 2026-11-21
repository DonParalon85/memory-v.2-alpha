#!/usr/bin/env bash
# Memory v2 - Linux installer (offline wheels bundled).
#
#   bash install.sh
#   MEMORY_INSTALL_DIR=/opt/memoryv2 MEMORY_PORT=8002 bash install.sh
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_SRC="$SCRIPT_DIR/payload/app"
WHEELS="$SCRIPT_DIR/payload/wheels"
INSTALL_DIR="${MEMORY_INSTALL_DIR:-$HOME/.local/share/memoryv2}"
PORT="${MEMORY_PORT:-8002}"
HOST="${MEMORY_HOST:-127.0.0.1}"
TOTAL_STAGES=9
STAGE=0

mkdir -p "$INSTALL_DIR/logs"
STATUS_FILE="$INSTALL_DIR/logs/install-status.json"

log() { printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"; }

write_status() {
    local stage="$1"
    local percent="$2"
    local message="$3"
    message="${message//\"/\\\"}"
    printf '{"stage":"%s","percent":%s,"message":"%s","updated":"%s"}\n' \
        "$stage" "$percent" "$message" "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" \
        > "$STATUS_FILE" 2>/dev/null || true
}

stage() {
    STAGE=$((STAGE + 1))
    if [ "$STAGE" -gt "$TOTAL_STAGES" ]; then STAGE=$TOTAL_STAGES; fi
    local percent=$((STAGE * 100 / TOTAL_STAGES))
    log "[$STAGE/$TOTAL_STAGES] $*"
    write_status step "$percent" "$*"
}

die() { log "ERROR: $*"; write_status error 100 "$*"; exit 1; }

if [ "$(id -u)" -eq 0 ]; then SUDO=""; else SUDO="sudo"; fi

have_python312() {
    command -v python3.12 >/dev/null 2>&1 &&
        python3.12 -c 'import sys; sys.exit(0 if sys.version_info[:2] == (3, 12) else 1)'
}

install_python() {
    log "Python 3.12 не найден, пробую установить"
    if command -v apt-get >/dev/null 2>&1; then
        $SUDO apt-get update -y
        $SUDO apt-get install -y python3.12 python3.12-venv
    elif command -v dnf >/dev/null 2>&1; then
        $SUDO dnf install -y python3.12
    elif command -v yum >/dev/null 2>&1; then
        $SUDO yum install -y python3.12
    elif command -v pacman >/dev/null 2>&1; then
        $SUDO pacman -Sy --noconfirm python
    elif command -v zypper >/dev/null 2>&1; then
        $SUDO zypper install -y python312
    else
        die "Не найден менеджер пакетов. Установите Python 3.12 вручную."
    fi
}

wait_health() {
    local attempt=0
    while [ "$attempt" -lt 30 ]; do
        attempt=$((attempt + 1))
        if "$VENV/bin/python" -c \
            "import urllib.request; urllib.request.urlopen('http://127.0.0.1:$PORT/health', timeout=2)" \
            >/dev/null 2>&1; then
            return 0
        fi
        sleep 0.7
    done
    return 1
}

[ -d "$APP_SRC" ] || die "Не найден payload/app рядом со скриптом"
[ -d "$WHEELS" ] || die "Не найден payload/wheels рядом со скриптом"

detected_lang="en"
case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in
    ru*|uk*|be*) detected_lang="ru" ;;
esac

LANGUAGE_CODE="${MEMORY_LANGUAGE:-}"
if [ -z "$LANGUAGE_CODE" ]; then
    if [ -t 0 ]; then
        read -r -p "Язык интерфейса / Interface language [ru/en] ($detected_lang): " answer || true
        LANGUAGE_CODE="${answer:-$detected_lang}"
    else
        LANGUAGE_CODE="$detected_lang"
    fi
fi
case "$LANGUAGE_CODE" in
    ru|en) ;;
    *) LANGUAGE_CODE="$detected_lang" ;;
esac
log "Язык интерфейса: $LANGUAGE_CODE (система: ${LANG:-неизвестно})"

log "Установка Memory v2 в $INSTALL_DIR, порт $PORT"

stage "Проверка окружения"
stage "Проверка Python 3.12"
if ! have_python312; then
    if [ "${MEMORY_OFFLINE:-0}" = "1" ]; then
        die "Python 3.12 не найден. Офлайн-режим: установите python3.12 и python3.12-venv вручную."
    fi
    install_python
    have_python312 || die "Python 3.12 всё ещё недоступен. Установите его и повторите."
fi
PYTHON="$(command -v python3.12)"
log "Python: $("$PYTHON" --version 2>&1)"

if ! "$PYTHON" -m venv --help >/dev/null 2>&1; then
    log "Модуль venv отсутствует — устанавливаю"
    if command -v apt-get >/dev/null 2>&1; then
        $SUDO apt-get install -y python3.12-venv
    elif command -v dnf >/dev/null 2>&1; then
        $SUDO dnf install -y python3.12-venv
    elif command -v zypper >/dev/null 2>&1; then
        $SUDO zypper install -y python312-venv
    else
        die "Нет модуля venv для Python 3.12. Установите пакет python3.12-venv."
    fi
fi

stage "Копирование файлов"
mkdir -p "$INSTALL_DIR"
cp -a "$APP_SRC/." "$INSTALL_DIR/"

if [ -f "$INSTALL_DIR/extension/manifest.json" ]; then
    log "Расширение браузера: $INSTALL_DIR/extension"
else
    log "WARNING: расширение браузера не найдено в payload"
fi

stage "Виртуальное окружение"
VENV="$INSTALL_DIR/.venv"
if [ ! -x "$VENV/bin/python" ]; then
    "$PYTHON" -m venv "$VENV"
fi

stage "Установка зависимостей"
"$VENV/bin/python" -m pip install --no-index --find-links "$WHEELS" --disable-pip-version-check \
    -r "$INSTALL_DIR/api/requirements.txt" \
    -r "$INSTALL_DIR/mcp/requirements.txt"

if [ ! -f "$INSTALL_DIR/.env" ]; then
    log "Создание .env"
    cat > "$INSTALL_DIR/.env" <<EOF
# Memory v2 - local install
MEMORY_HOST=$HOST
MEMORY_PORT=$PORT
MEMORY_DB=data/memory_v2.db
MEMORY_SCHEMA=migrations/schema.sql
MEMORY_API_TOKEN=
MEMORY_BACKUP_KEEP=14
MEMORY_LANGUAGE=$LANGUAGE_CODE
EOF
fi

if [ "$HOST" != "127.0.0.1" ] && [ "$HOST" != "localhost" ] && [ "$HOST" != "::1" ]; then
    log "WARNING: API will be reachable over the network. Set MEMORY_API_TOKEN in .env and open the port in the firewall."
fi

stage "Инициализация базы данных"
MEMORY_DB="$INSTALL_DIR/data/memory_v2.db" \
MEMORY_SCHEMA="$INSTALL_DIR/migrations/schema.sql" \
MEMORY_LOG_DIR="$INSTALL_DIR/logs" \
    "$VENV/bin/python" "$INSTALL_DIR/api/init_db.py"

stage "Настройка службы"
STARTED=0
if command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
    log "Настройка пользовательской службы systemd"
    UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
    mkdir -p "$UNIT_DIR"

    # WorkingDirectory does not strip shell quotes. Escape spaces instead.
    UNIT_WORKDIR="$INSTALL_DIR"
    case "$UNIT_WORKDIR" in
        *" "*|*\\*) UNIT_WORKDIR=$(printf '%s' "$INSTALL_DIR" | sed 's/\\/\\\\/g; s/ /\\x20/g') ;;
    esac

    cat > "$UNIT_DIR/memory-v2.service" <<EOF
[Unit]
Description=Memory v2 API
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=$UNIT_WORKDIR
ExecStart="$VENV/bin/python" "$INSTALL_DIR/start_memory.py"
Environment=PYTHONUNBUFFERED=1
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
EOF
    systemctl --user daemon-reload
    systemctl --user reset-failed memory-v2.service >/dev/null 2>&1 || true
    if systemctl --user enable --now memory-v2.service; then
        for _ in 1 2 3 4 5 6 7 8 9 10; do
            if systemctl --user is-active --quiet memory-v2.service; then
                STARTED=1
                break
            fi
            sleep 0.5
        done
    fi

    if [ "$STARTED" -eq 1 ]; then
        log "Служба memory-v2.service active (running)"
    else
        log "ERROR: служба memory-v2.service не запустилась"
        systemctl --user status memory-v2.service --no-pager || true
        systemctl --user disable memory-v2.service >/dev/null 2>&1 || true
    fi
fi

if [ "$STARTED" -eq 0 ]; then
    log "systemd не поднял службу — запуск в фоне через nohup"
    mkdir -p "$INSTALL_DIR/logs"
    nohup "$VENV/bin/python" "$INSTALL_DIR/start_memory.py" \
        >>"$INSTALL_DIR/logs/console.log" 2>&1 &
    echo $! > "$INSTALL_DIR/memory-v2.pid"
fi

stage "Запуск API"
if wait_health; then
    log "API отвечает: http://127.0.0.1:$PORT/health"
    "$VENV/bin/python" - "$PORT" "$LANGUAGE_CODE" <<'PY' || log "WARNING: не удалось сохранить язык интерфейса"
import json
import sys
import urllib.request

port, language = sys.argv[1], sys.argv[2]
request = urllib.request.Request(
    f"http://127.0.0.1:{port}/settings",
    data=json.dumps({"language": language}).encode("utf-8"),
    headers={"Content-Type": "application/json"},
    method="PUT",
)
urllib.request.urlopen(request, timeout=10).read()
print("language:", language)
PY
else
    if [ -f "$INSTALL_DIR/logs/startup.log" ]; then
        tail -20 "$INSTALL_DIR/logs/startup.log" || true
    fi
    die "API не ответил за 20 секунд. Смотрите $INSTALL_DIR/logs/startup.log"
fi

stage "Завершение"
write_status done 100 "Установка завершена"

cat <<EOF

Установка завершена.
  Интерфейс:    http://127.0.0.1:$PORT/ui/
  Документация: http://127.0.0.1:$PORT/docs
  Каталог:      $INSTALL_DIR

Расширение браузера:
  $INSTALL_DIR/extension
  chrome://extensions -> Режим разработчика -> Загрузить распакованное
  (при первом запуске Memory показывает шаги и скачивание ZIP)

Управление (systemd):
  systemctl --user status memory-v2
  systemctl --user restart memory-v2
  systemctl --user disable --now memory-v2

EOF
