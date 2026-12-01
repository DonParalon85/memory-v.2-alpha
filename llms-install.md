# Memory v2 — установка агентом

Этот файл описывает, как поднять Memory v2 и подключить MCP-сервер.
Рассчитан и на человека, и на агента, который выполняет шаги сам.

## Что это

Memory v2 — локальная долговременная память для AI-агентов. Один SQLite-файл:
проекты → ветки диалогов → сообщения, плюс «устойчивые факты» (решения,
ограничения, предпочтения). Облака, аккаунта и телеметрии нет.

Две части:

1. **HTTP API** — читает и пишет SQLite, отдаёт REST и веб-интерфейс на `/ui/`.
2. **MCP-сервер** — тонкая обёртка над API, говорит по stdio, публикуется как
   пакет `memory-v2-mcp`.

MCP-сервер не открывает базу сам: ему нужен запущенный API.

## Требования

- Python 3.12 (для API из исходников) **или** Docker.
- Любой MCP-клиент: Claude Desktop, Claude Code, Cursor, Cline, OpenCode.
- Около 150 МБ на диске.

## Шаг 1. Запустить API

Вариант с Docker (рекомендуется):

```sh
git clone https://github.com/DonParalon85/memory-v.2-alpha
cd memory-v.2-alpha
docker compose up -d --build
```

Вариант без Docker:

```sh
python3.12 -m venv .venv
. .venv/bin/activate
pip install -r api/requirements.txt
MEMORY_DB="$PWD/data/memory_v2.db" python api/init_db.py
MEMORY_DB="$PWD/data/memory_v2.db" uvicorn app_v2:app --app-dir api --port 8002
```

Проверка: `curl http://127.0.0.1:8002/health` → `{"status":"healthy",...}`.
Веб-интерфейс: <http://127.0.0.1:8002/ui/>.

## Шаг 2. Подключить MCP-сервер

Запуск без установки (нужен `uv`):

```sh
uvx memory-v2-mcp
```

Или установить:

```sh
pip install memory-v2-mcp
memory-v2-mcp
```

## Шаг 3. Прописать клиент

Claude Desktop (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "memory-v2": {
      "command": "uvx",
      "args": ["memory-v2-mcp"],
      "env": { "MEMORY_API": "http://127.0.0.1:8002" }
    }
  }
}
```

Cursor (`.cursor/mcp.json`) и Claude Code — так же. Готовые примеры лежат в
[`mcp/examples/`](mcp/examples/).

Переменные окружения:

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `MEMORY_API` | `http://127.0.0.1:8002` | адрес API |
| `MEMORY_API_TOKEN` | — | bearer-токен, если API слушает не только loopback |

## Шаг 4. Проверить

В клиенте вызови `memory_health` — должен вернуться статус API и версия.
Затем `memory_list_projects` — список проектов (сначала пустой).

Первое сохранение факта:

```
memory_upsert(project_id=1, memory_type="decision",
              content="Память храним в SQLite, без облака", importance=8)
```

## Инструменты

| Инструмент | Назначение |
|---|---|
| `memory_health` | доступность API |
| `memory_list_projects` | список проектов |
| `memory_create_project` | создать проект |
| `memory_project_context` | проект и его ветки |
| `memory_search` | поиск по фактам и сообщениям |
| `memory_archive_conversation` | идемпотентно сохранить ветку |
| `memory_upsert` | сохранить факт, решение, ограничение |
| `memory_get` | прочитать факт по id |
| `memory_list_memories` | список фактов с фильтрами |
| `memory_deprecate` | устареть факт, опционально со ссылкой на замену |

## Если что-то не работает

- **`memory_health` падает** — API не запущен или слушает другой порт; проверь
  `MEMORY_API`.
- **`401` от API** — задан `MEMORY_API_TOKEN`, но клиент его не передал.
- **Порт занят** — поменяй `MEMORY_PORT` (API) и `MEMORY_API` (клиент) вместе.
- **Windows** — установщик не подписан, SmartScreen предупредит; это ожидаемо
  для alpha.
- **Пустая база после обновления** — проверь путь `MEMORY_DB`; по умолчанию
  используется `data/memory_v2.db` относительно каталога запуска.

## Статус

Alpha `2.1.0-alpha.3`. Перед обновлением делай копию `data/memory_v2.db`.
Лицензия MIT. Репозиторий: <https://github.com/DonParalon85/memory-v.2-alpha>
