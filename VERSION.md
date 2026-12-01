# Memory v2

Version: **2.1.0-alpha.4**
Date: 2026-12-01
API version: 2.1.0
Browser extension: 1.1.3 (Chrome/Edge/Chromium + Firefox experimental)

## Status

- projects / branches / messages: OK
- durable memories and supersede links: OK
- FTS5 + Russian morphology: OK
- idempotent conversation archive: OK
- MCP stdio server (7 tools): OK
- web UI (CRUD, search, triggers, settings, onboarding): OK
- browser extension (context menu, `mem` + Tab, popup): OK
- offline Windows installer: tested on Windows 10/11 x64
- offline Linux installer: tested with Python 3.12, x86_64
- CI integration test: 13/13 MCP checks on Python 3.12
- MCP tool surface: 10 tools (added `memory_create_project`, `memory_get`, `memory_list_memories`)
- Offline installers in Releases are from 2.1.0-alpha.2; the MCP package is released separately

## Notes

- The project is alpha. Back up `data/memory_v2.db` before upgrades.
- The Windows installer is unsigned; SmartScreen may warn.
- The Linux installer uses systemd when available and falls back to `nohup`.
- The browser extension has a Chromium build and an experimental Firefox build
  (separate manifest, event page; permanent Firefox install requires AMO signing).
