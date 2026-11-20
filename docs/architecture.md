# Architecture

## Components

```text
AI agent (Claude, Cursor, Cline, …)
        │  stdio MCP
        ▼
  mcp/server.py ──────────────┐
                              │ HTTP
Browser UI / extension ───────┤
OpenCode sync / importers ────┤
                              ▼
                     Memory API (FastAPI)
                              │
              ┌───────────────┼────────────────┐
              ▼               ▼                ▼
          SQLite DB       FTS5 indexes     backups
```

The MCP server and connectors never open the SQLite file; they use the HTTP API.
That keeps one write path and lets the database stay local.

## Data model

- **Project** — a long-lived topic. One project can contain dozens of branches.
- **Conversation** — one dialog branch. `external_id` gives idempotent archiving;
  `archive_key` is the stable unique key.
- **Message** — `user` / `assistant` text, ordered by insertion.
- **Memory** — a durable fact, decision, constraint or preference. It has
  `type`, `importance`, `confidence`, `status` (`confirmed`, `proposed`,
  `deprecated`), `modality`, optional `supersedes_id`, and optional `title`/`url`
  for browser captures.
- **Event** — reserved for future timeline/operation records.
- **Settings** — key/value store for language, AI agent, triggers, onboarding and
  extension status.

The schema is in [`migrations/schema.sql`](../migrations/schema.sql).

## Conversation archive

`POST /conversations/archive`:

1. Finds an existing conversation by `external_id` (or a fallback key).
2. Creates it if missing.
3. Computes message fingerprints and skips messages already stored.
4. Appends new messages in order.

The result is `created`, `appended` or `unchanged`, with `added_messages` and
`skipped_messages`. This makes periodic sync safe.

## Message provenance and revisions

Every message stores an immutable `source_fingerprint` (role + original text).
The archive compares incoming messages with that fingerprint, not with the
current edited content. This is what makes an edit safe: the next sync will not
re-append the original text as a duplicate.

Edits keep the old version in `message_revisions` and bump `revision`; the UI
shows an “edited” badge and a revision history. Deletes are soft
(`deleted_at`), remain restorable, and are excluded from search and normal
branch views. `expected_revision` provides optimistic concurrency: a stale edit
returns `409` instead of overwriting a newer one.

## Search

- FTS5 over normalized memory text and messages.
- `pymorphy3` lemmatization for Russian; English and technical tokens are
  lowercased.
- A strict pass requires all query tokens; a softer prefix pass fills results if
  needed.
- `include_messages=true` searches both durable memories and the message archive;
  `project_id` scopes the search.
- Messages and memories are indexed by triggers, so no manual reindex is needed.

## Web UI

The UI is static HTML/CSS/JS served by FastAPI at `/ui/`; there is no Node.js
build step. It covers:

- project list and CRUD;
- memory cards with type, importance, confidence, status, title and URL;
- branches and messages, including manual message editing;
- search across memories and messages;
- RU/EN localization;
- trigger preview/apply;
- settings and first-run onboarding;
- extension download and installation help.

## Browser extension

MV3 extension for Chromium browsers:

- context menu capture into a new or existing project;
- `mem` + Tab commands;
- toolbar popup for selection/page capture;
- `POST /capture` with title, URL and duplicate protection;
- localhost-only host permissions by default.

The extension runs in the browser and talks to the local API; it does not read
pages except on an explicit user action.

## Auth and exposure

- Default bind: `127.0.0.1`.
- If `MEMORY_API_TOKEN` is set, protected routes require a bearer token.
- If the token is empty, only loopback clients are served (fail-closed).
- Docker Compose publishes the port on `127.0.0.1` and sets
  `MEMORY_TRUST_BRIDGE=1` so the bridge client can reach the local container.
- For LAN access, set a token and use a reverse proxy with HTTPS.

## Installers

- **Windows:** per-user install, bundled Python 3.12, offline wheels, scheduled
  task at logon, desktop shortcuts, extension folder, logs, uninstall/export.
- **Linux:** per-user install, Python 3.12, manylinux wheels, user systemd service
  or nohup fallback, extension folder, uninstall/export.
- **Docker:** reproducible server install from source; the container stores the
  database in a mounted `data/` directory.

## Storage and backups

- SQLite in `MEMORY_DB` (default `data/memory_v2.db`; Docker uses
  `/data/memory_v2.db`).
- Backups use the SQLite backup API (`scripts/memory-backup.sh`).
- Logs rotate at 5 MB × 3 (`logs/api.log`, `logs/error.log`).
- `/diagnostics` reports versions, uptime, database path/size, table counts and
  recent errors.
