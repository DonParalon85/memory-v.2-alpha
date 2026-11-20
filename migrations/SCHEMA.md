# Memory v2 — схема БД (2026-11-18)

> **2.1:** `messages` additionally has `source_fingerprint`, `revision`,
> `updated_at`, `edited_at`, `edited_by`, `manual_override`, `deleted_at`,
> `deleted_by`; new table `message_revisions`. See `migrations/schema.sql`.

Источник: `memory_v2.db`

## Таблицы

### `conversations` — 4 строк

| # | Колонка | Тип | NotNull | Default | PK |
|---|---|---|---|---|---|
| 0 | `id` | INTEGER | 0 | None | 1 |
| 1 | `project_id` | INTEGER | 0 | None | 0 |
| 2 | `title` | TEXT | 0 | None | 0 |
| 3 | `source` | TEXT | 0 | None | 0 |
| 4 | `started_at` | TEXT | 1 | CURRENT_TIMESTAMP | 0 |
| 5 | `ended_at` | TEXT | 0 | None | 0 |
| 6 | `archive_key` | TEXT | 0 | None | 0 |

### `events` — 0 строк

| # | Колонка | Тип | NotNull | Default | PK |
|---|---|---|---|---|---|
| 0 | `id` | INTEGER | 0 | None | 1 |
| 1 | `project_id` | INTEGER | 0 | None | 0 |
| 2 | `event_type` | TEXT | 1 | None | 0 |
| 3 | `content` | TEXT | 1 | None | 0 |
| 4 | `source` | TEXT | 0 | None | 0 |
| 5 | `created_at` | TEXT | 1 | CURRENT_TIMESTAMP | 0 |

### `memories` — 73 строк

| # | Колонка | Тип | NotNull | Default | PK |
|---|---|---|---|---|---|
| 0 | `id` | INTEGER | 0 | None | 1 |
| 1 | `project_id` | INTEGER | 0 | None | 0 |
| 2 | `type` | TEXT | 1 | None | 0 |
| 3 | `content` | TEXT | 1 | None | 0 |
| 4 | `source` | TEXT | 0 | None | 0 |
| 5 | `importance` | INTEGER | 1 | 5 | 0 |
| 6 | `confidence` | INTEGER | 1 | 10 | 0 |
| 7 | `created_at` | TEXT | 1 | CURRENT_TIMESTAMP | 0 |
| 8 | `updated_at` | TEXT | 1 | CURRENT_TIMESTAMP | 0 |
| 9 | `expires_at` | TEXT | 0 | None | 0 |
| 10 | `status` | TEXT | 1 | 'proposed' | 0 |
| 11 | `modality` | TEXT | 1 | 'assertion' | 0 |
| 12 | `source_message_id` | INTEGER | 0 | None | 0 |
| 13 | `source_role` | TEXT | 0 | None | 0 |
| 14 | `quote` | TEXT | 0 | None | 0 |
| 15 | `normalized_hash` | TEXT | 0 | None | 0 |
| 16 | `supersedes_id` | INTEGER | 0 | None | 0 |

### `memories_fts` — 73 строк

| # | Колонка | Тип | NotNull | Default | PK |
|---|---|---|---|---|---|
| 0 | `content` |  | 0 | None | 0 |

### `memories_fts_norm` — 73 строк

| # | Колонка | Тип | NotNull | Default | PK |
|---|---|---|---|---|---|
| 0 | `content` |  | 0 | None | 0 |

### `memories_fts_norm_content` — 73 строк

| # | Колонка | Тип | NotNull | Default | PK |
|---|---|---|---|---|---|
| 0 | `id` | INTEGER | 0 | None | 1 |
| 1 | `c0` |  | 0 | None | 0 |

### `messages` — 29 строк

| # | Колонка | Тип | NotNull | Default | PK |
|---|---|---|---|---|---|
| 0 | `id` | INTEGER | 0 | None | 1 |
| 1 | `conversation_id` | INTEGER | 1 | None | 0 |
| 2 | `role` | TEXT | 1 | None | 0 |
| 3 | `content` | TEXT | 1 | None | 0 |
| 4 | `created_at` | TEXT | 1 | CURRENT_TIMESTAMP | 0 |

### `messages_fts` — 29 строк

| # | Колонка | Тип | NotNull | Default | PK |
|---|---|---|---|---|---|
| 0 | `content` |  | 0 | None | 0 |

### `messages_fts_content` — 29 строк

| # | Колонка | Тип | NotNull | Default | PK |
|---|---|---|---|---|---|
| 0 | `id` | INTEGER | 0 | None | 1 |
| 1 | `c0` |  | 0 | None | 0 |

### `projects` — 9 строк

| # | Колонка | Тип | NotNull | Default | PK |
|---|---|---|---|---|---|
| 0 | `id` | INTEGER | 0 | None | 1 |
| 1 | `name` | TEXT | 1 | None | 0 |
| 2 | `description` | TEXT | 0 | None | 0 |
| 3 | `status` | TEXT | 1 | 'active' | 0 |
| 4 | `created_at` | TEXT | 1 | CURRENT_TIMESTAMP | 0 |
| 5 | `updated_at` | TEXT | 1 | CURRENT_TIMESTAMP | 0 |

## Индексы
- `idx_conversations_archive_key` на `conversations`: `CREATE UNIQUE INDEX idx_conversations_archive_key
        ON conversations(archive_key)
        WHERE archive_key IS NOT NULL
        `
- `idx_events_created` на `events`: `CREATE INDEX idx_events_created
ON events(created_at)`
- `idx_events_project` на `events`: `CREATE INDEX idx_events_project
ON events(project_id)`
- `idx_memories_importance` на `memories`: `CREATE INDEX idx_memories_importance
ON memories(importance)`
- `idx_memories_project` на `memories`: `CREATE INDEX idx_memories_project
ON memories(project_id)`
- `idx_memories_project_hash` на `memories`: `CREATE UNIQUE INDEX idx_memories_project_hash
        ON memories(project_id, normalized_hash)
        `
- `idx_memories_status` на `memories`: `CREATE INDEX idx_memories_status
        ON memories(status)
        `
- `idx_memories_type` на `memories`: `CREATE INDEX idx_memories_type
ON memories(type)`
- `idx_messages_conversation` на `messages`: `CREATE INDEX idx_messages_conversation
ON messages(conversation_id)`

## Триггеры
- `conversations_bd` на `conversations`
- `memories_ad` на `memories`
- `memories_ai` на `memories`
- `memories_au` на `memories`
- `messages_ad` на `messages`
- `messages_ai` на `messages`
- `messages_au` на `messages`

## FTS5
- `memories_fts` — внешний контент `memories`, точный поиск.
- `memories_fts_norm` — леммы/основы (pymorphy3), rowid = memories.id.
- `messages_fts` — нормализованные сообщения, rowid = messages.id.

## Проверка

- `PRAGMA integrity_check`: **ok**
- `foreign_key_check`: пусто
- размер файла: 2383872 байт

