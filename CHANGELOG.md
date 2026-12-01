# Changelog

## 2.1.0-alpha.4 — 2026-12-01

MCP tool surface update. The MCP server is published separately on PyPI, so this
release ships as `memory-v2-mcp 2.1.0a4`; the offline installers in Releases
remain from 2.1.0-alpha.2.

### Added

- `memory_create_project` — create a project container without touching the web UI.
- `memory_get` — read a single durable memory by id, with status and supersede links.
- `memory_list_memories` — list facts with `project_id`, `type`, `status` and
  `limit` filters; cheaper than restoring a whole project with
  `memory_project_context`.
- Server instructions now explain when to use `memory_search` versus
  `memory_project_context` versus `memory_list_memories`.

### Notes

- Tool names keep the `memory_` prefix; existing tools are unchanged, no breaking
  changes for current clients.

## 2.1.0-alpha.2 — 2026-11-21

Installer hotfix found during the Linux Mint 22.3 + Firefox test.

### Fixed

- systemd unit: `WorkingDirectory` is no longer wrapped in shell quotes
  (systemd does not strip them); spaces are escaped as `\x20`.
- The installer verifies that `memory-v2.service` is actually active; if it is
  not, it disables the broken unit and falls back to `nohup` with a visible
  warning.
- If the API still does not answer after startup, `install.sh` exits non-zero
  instead of printing “Установка завершена” with exit 0.
- The installed `extension/firefox/` folder contains a ready Firefox build with
  `manifest.json`, so `about:debugging` can load it directly.
- Documented the Firefox asset vs. installed `extension/firefox/` path.

## 2.1.0-alpha.1 — 2026-11-20

Third improvement stage: provenance, safe editing, large-branch UI and
installer progress.

### Added

- Immutable `source_fingerprint` for every message; archive idempotency now
  compares the source, not the current edited text.
- `message_revisions` table and revision history in the UI.
- Soft delete / restore for messages; deleted messages are excluded from search
  and can be shown with the “Deleted” toggle.
- Optimistic concurrency via `expected_revision`; stale edits return `409`.
- Paginated message loading (`limit`, `before_id`), load-earlier, in-branch
  search and jump-to-message.
- Role editing in the message editor; edit reason and “edited” badge.
- One-click SQLite backup API and JSON project export.
- Windows installer status window (WinForms) and Linux stage progress with
  `logs/install-status.json`.
- `MEMORY_OFFLINE=1` Linux preflight with a clear error when Python 3.12 is
  missing.
- Regression test for edit → re-archive, soft delete, restore, pagination,
  backup and JSON export; wired into CI.
- Firefox extension build (experimental) from the same source with a separate
  manifest/event page.

### Fixed

- Docker image now includes `web/` and `extension/` so `/ui/` and
  `/extension.zip` work inside the container.
- Message edit no longer causes a re-sync duplicate.
- JSON/UI message timestamps use revision-based conflict detection because
  SQLite timestamps have one-second resolution.

## 2.0.0-alpha.1 — 2026-11-20

First public alpha snapshot.

### Added

- Projects → branches → messages with idempotent conversation archive.
- Durable memories with type, importance, confidence, status and supersede links.
- SQLite FTS5 search with Russian morphology (`pymorphy3`), project filter and
  message search.
- FastAPI REST API, Swagger UI and `/diagnostics`.
- MCP stdio server with seven tools: health, projects, project context, search,
  archive, upsert and deprecate.
- Static web UI with project/memory/conversation/message CRUD, search, triggers,
  settings, RU/EN localization and first-run onboarding.
- Browser extension 1.1.3 for Chrome/Edge/Chromium:
  - context menu capture into a new or existing project;
  - `mem` + Tab commands;
  - toolbar popup with selection/page capture;
  - icons, badge feedback and onboarding help.
- Firefox extension (experimental) built from the same source:
  - separate `manifest.firefox.json` with an event page instead of a service worker;
  - temporary load via `about:debugging`; permanent install requires AMO signing;
  - `scripts/build_extension.py` produces Chrome and Firefox packages.
- `POST /capture` with title/URL and per-project duplicate protection.
- RU/EN trigger phrases (`Новый проект:`, `Запомни:`, `Решение:`,
  `New project:`, `Remember:`, `Decision:` and others) with preview/apply.
- Settings store: language, AI agent, triggers, onboarding, extension status.
- Offline Windows installer: per-user install, bundled Python 3.12, 36 wheels,
  autostart task, shortcuts, logs, uninstall with project export.
- Offline Linux installer: Python 3.12, 35 manylinux wheels, user systemd
  service or nohup fallback, uninstall with project export.
- Cross-platform MCP smoke test and GitHub Actions CI workflow.
- Dockerfile and `docker compose` path.

### Fixed

- MCP SDK v2 compatibility (`MCPServer`, with a v1 `FastMCP` fallback).
- Docker bridge authentication via `MEMORY_TRUST_BRIDGE` (loopback-published
  port only).
- Unknown-tool test expectation (`result.isError`).
- POSIX-only `select` in the MCP test replaced with a portable queue reader.
- PowerShell 5.1 UTF-8 BOM handling and UTF-8 Python logs.
- Extension boolean settings (`"0"` no longer truthy).
- PowerShell project-export variable collision.
- Cached extension scripts after an update; stale `mem` suggestions.
- Linux installer live-tested; nohup fallback verified.

### Known limitations

- Windows installer is an unsigned `.bat` + PowerShell package, not a signed
  `.exe`; SmartScreen may warn.
- Linux installer's systemd path was not exercised in the container test;
  nohup fallback works.
- Firefox build is experimental and requires AMO signing for permanent install;
  Chrome/Edge use the standard unpacked developer flow.
- Search-engine query strings cannot be captured by a website/extension; use
  the context menu, `mem` + Tab or the popup.
- The project is alpha; schema migrations are not yet managed by Alembic.
