# Интеграции: любые ИИ-клиенты, не только OpenCode

Memory v2 не привязана к конкретной модели или приложению. Есть три независимых
канала, и OpenCode использует только один из них.

| Канал | Кто использует | Зависимость от OpenCode |
|---|---|---|
| **MCP (stdio)** | Claude Desktop, Claude Code, Cursor, Cline, Continue, Windsurf, Zed и любой MCP-клиент | нет |
| **REST + OpenAPI** | любые языки, n8n, Zapier, собственные агенты, Ollama/LM Studio | нет |
| **Импорт истории** `connectors\generic_import.py` | ChatGPT, Claude, Gemini, локальные чаты | нет |
| Автосинк `connectors\opencode\windows-sync.py` | только OpenCode | да, опционален |

Отключить автосинк, если он не нужен:

```powershell
schtasks /Change /TN "MemoryV2 OpenCode Sync" /DISABLE
```

## 1. MCP — стандарт для агентов

Сервер: `mcp\server.py`, транспорт stdio, инструменты:
`memory_health`, `memory_list_projects`, `memory_project_context`,
`memory_search`, `memory_archive_conversation`, `memory_upsert`, `memory_deprecate`.

Конфигурация одинаковая по смыслу у всех клиентов (`mcpServers`):

```json
{
  "mcpServers": {
    "memory-v2": {
      "command": "C:\\path\\to\\memory_v2.0\\.venv\\Scripts\\python.exe",
      "args": ["C:\\path\\to\\memory_v2.0\\mcp\\server.py"],
      "env": { "MEMORY_API": "http://127.0.0.1:8002" }
    }
  }
}
```

Где это лежит у популярных клиентов (Windows):

| Клиент | Файл |
|---|---|
| Claude Desktop | `%APPDATA%\Claude\claude_desktop_config.json` |
| Cursor | `%USERPROFILE%\.cursor\mcp.json` (или `.cursor\mcp.json` в проекте) |
| Cline (VS Code) | настройки расширения → MCP Servers |
| Continue | `config.yaml` → `mcpServers` |
| Windsurf | `%USERPROFILE%\.codeium\windsurf\mcp_config.json` |
| Zed | `settings.json` → `context_servers` |

Точные имена ключей у части клиентов отличаются; общий принцип — команда,
аргументы и переменные окружения, как в примере выше.

Проверка без конкретного клиента (чистый протокол):

```powershell
$env:MEMORY_API='http://127.0.0.1:8002'
.\.venv\Scripts\python.exe .\mcp\test_server.py
```

## 2. REST — любой язык и любая нейросеть

Интерактивная документация: `http://127.0.0.1:8002/docs`, схема OpenAPI:
`/openapi.json`. Аутентификация не нужна для localhost; при выносе в сеть —
`Authorization: Bearer <MEMORY_API_TOKEN>`.

| Задача | Запрос |
|---|---|
| проекты | `GET /projects`, `POST /projects` |
| контекст | `GET /projects/{id}/context` |
| поиск | `GET /memories/search?q=...&include_messages=true` |
| сохранить факт | `POST /memories/upsert` |
| архив диалога | `POST /conversations/archive` |
| диагностика | `GET /diagnostics` |

Пример:

```bash
curl -s "http://127.0.0.1:8002/memories/search?q=деплой&include_messages=true"
```

### OpenAI / DeepSeek / Ollama / LM Studio (function calling)

`integrations\tools.openai.json` — готовое описание инструментов в формате
OpenAI tools. Подходит для OpenAI API, DeepSeek, OpenRouter, Ollama и LM Studio
(у них совместимый формат function calling).

```python
import json, openai

tools = json.load(open("integrations/tools.openai.json", encoding="utf-8"))
# ... модель вызывает tool -> выполняете HTTP-запрос к Memory и возвращаете JSON
```

### Anthropic Claude (tool use)

Тот же набор функций, но поле `input_schema` вместо `parameters`:

```python
tools = [{
    "name": t["function"]["name"],
    "description": t["function"]["description"],
    "input_schema": t["function"]["parameters"],
} for t in json.load(open("integrations/tools.openai.json", encoding="utf-8"))]
```

Для Claude Desktop проще не tool use, а MCP-конфиг из раздела 1.

## 3. Импорт переписок из других чатов

`connectors\generic_import.py` понимает JSON, JSONL и текст/Markdown с ролями.
Импорт идемпотентен: повторный запуск не создаёт дублей (ключ — хеш файла или
`--external-id`).

```powershell
# JSON: [{"role":"user","content":"..."}, ...]
.\.venv\Scripts\python.exe .\connectors\generic_import.py `
  --file chatgpt-export.json --project-id 2 --title "ChatGPT: перенос" --source chatgpt

# Markdown/текст: "## user" / "User:" / "Пользователь:"
.\.venv\Scripts\python.exe .\connectors\generic_import.py `
  --file dialog.md --project-id 2 --source claude

# только разобрать, не отправлять
.\.venv\Scripts\python.exe .\connectors\generic_import.py --file dialog.md --dry-run
```

Экспорты с вложенной структурой (например, полный `conversations.json` ChatGPT)
нужно предварительно привести к списку сообщений или JSONL.

## Ротация моделей

Никаких моделей в конфигурации Memory нет: любая нейросеть обращается к одному и
тому же локальному REST/MCP. Смена модели или приложения не требует миграции
данных — меняется только клиент.
