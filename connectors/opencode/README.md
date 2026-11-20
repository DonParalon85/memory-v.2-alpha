# OpenCode connector

Appends active OpenCode sessions to Memory v2 every 15 minutes.

## How it works

`opencode-sync.py`:

1. Calls the OpenCode CLI through `docker exec` (configurable container name).
2. Lists sessions and selects those updated within `OPENCODE_SYNC_ACTIVE_SECONDS`
   (default: 6 hours).
3. Fetches each session's full export.
4. Redacts common secrets and posts the branch to
   `POST /conversations/archive` with `external_id = opencode:<sessionID>`.

Each session becomes a separate conversation inside the same Memory project.
Existing messages are skipped; new messages are appended.

## Environment

| Variable | Default | Meaning |
|---|---|---|
| `MEMORY_API` | `http://127.0.0.1:8002` | Memory API base URL |
| `MEMORY_TOKEN_FILE` | `~/.config/memory/token` | Bearer token file |
| `MEMORY_PROJECT_ID` | `1` | Target project |
| `OPENCODE_CONTAINER` | `opencode` | OpenCode container name |
| `OPENCODE_SERVER` | `http://127.0.0.1:4096` | OpenCode server URL |
| `OPENCODE_ENV_FILE` | `~/.config/opencode/.env` | Optional secrets file |
| `OPENCODE_SYNC_ACTIVE_SECONDS` | `21600` | Activity window |
| `OPENCODE_SYNC_LOG` | `~/.local/state/memory/opencode-sync.log` | Log |
| `OPENCODE_SYNC_STATE` | `~/.local/state/memory/opencode-sync-state.json` | State |

## systemd example

```ini
# ~/.config/systemd/user/opencode-sync.service
[Unit]
Description=Append active OpenCode sessions to Memory v2
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 %h/memory_v2.0/connectors/opencode/opencode-sync.py
Environment=PYTHONUNBUFFERED=1
```

```ini
# ~/.config/systemd/user/opencode-sync.timer
[Unit]
Description=Sync OpenCode to Memory every 15 minutes

[Timer]
OnBootSec=2min
OnUnitActiveSec=15min
Persistent=true

[Install]
WantedBy=timers.target
```

```sh
systemctl --user daemon-reload
systemctl --user enable --now opencode-sync.timer
```

## Security

The connector never prints the token. It redacts values from the configured
`.env` file and common `sk-...` / `PASSWORD=...` patterns. Treat conversation text as sensitive
anyway.
