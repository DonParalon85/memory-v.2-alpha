# Connectors

All connectors talk to the same Memory API. A connector only has to:

1. find the project (`GET /projects` or `POST /projects`);
2. archive a dialog branch with a stable `external_id`
   (`POST /conversations/archive`);
3. optionally upsert durable facts (`POST /memories/upsert`).

The archive endpoint is idempotent, so a connector can retry or run on a timer.

## Available

- **MCP server** — `mcp/`. Lets Claude Desktop, Claude Code, Cursor and other
  MCP clients search and write memory directly.
- **OpenCode** — `connectors/opencode/`. Syncs active sessions every 15 minutes.

## Planned

- **Claude Code / Codex** — session/export adapters.
- **ChatGPT / Claude export import** — one-off archive import.
- **Generic webhook** — `POST /conversations/archive` with an external id.
- **Browser extension** — save the current conversation as a branch.

Connectors must never print tokens and should redact common secret patterns
before sending text to the API.
