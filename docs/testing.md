# Testing on another machine

A clean machine is the most valuable test target. Use a normal user account, not
an administrator, and keep test data separate from any real Memory instance.

## Windows 10/11 — offline installer

- [ ] Download the `Windows-x64` release asset and extract it to a path with
      spaces and Cyrillic, for example `C:\Projects\Мои проекты\MemoryV2`.
- [ ] Run `windows\install-memory.bat`.
- [ ] Confirm the SmartScreen prompt is expected (unsigned installer) and choose
      **More info → Run anyway** only for a build you trust.
- [ ] Confirm Python 3.12 is installed per-user if it was missing.
- [ ] Confirm `http://127.0.0.1:8002/ui/` opens.
- [ ] Check `/diagnostics`, `/settings`, `/triggers/preview`, `/capture`.
- [ ] Check the desktop shortcuts: app and browser extension.
- [ ] Reboot and confirm the scheduled task starts the API after logon.
- [ ] Check a second install on port 8012 with `-Port 8012 -NoAutostart`.
- [ ] Uninstall with `uninstall-memory.ps1 -ExportOnly` and verify the `.txt`
      export; then uninstall normally.
- [ ] Install the extension in Chrome/Edge (Developer mode → Load unpacked) and
      test right-click, `mem` + Tab and the popup.

## Windows — developer path

- [ ] Install Python 3.12.
- [ ] `python -m venv .venv`
- [ ] `.venv\Scripts\pip install -r api\requirements.txt`
- [ ] `.venv\Scripts\pip install -r mcp\requirements.txt`
- [ ] `copy .env.example .env`
- [ ] `python api\init_db.py`
- [ ] `python start_memory.py`
- [ ] Run `mcp\test_server.py` against the local API.

## Linux — offline installer

- [ ] Use a clean x86_64 Linux with Python 3.12 (or a package manager that can
      install it).
- [ ] Extract the `Linux-x64` release asset.
- [ ] `bash linux/install.sh`.
- [ ] Confirm `systemctl --user status memory-v2` is active (or the nohup PID
      file exists when systemd is unavailable).
- [ ] Confirm `http://127.0.0.1:8002/ui/` opens.
- [ ] Reboot and confirm the user service starts after login.
- [ ] Check `MEMORY_HOST=0.0.0.0` with a token on a non-production port; confirm
      remote clients get `401` without the token.
- [ ] Run `uninstall.sh` and verify project export, then uninstall with
      `--remove-data`.

## Docker

- [ ] `cp .env.example .env`
- [ ] `docker compose up -d --build`
- [ ] Confirm `http://127.0.0.1:8002/ui/` and `/health`.
- [ ] Confirm the port is published on `127.0.0.1`, not `0.0.0.0`.
- [ ] `docker compose restart` and confirm the database survives.
- [ ] `docker compose down` and confirm the data directory remains.

## MCP

- [ ] Create `.venv-mcp`, install `mcp/requirements.txt`.
- [ ] Point `MEMORY_API` at a **test** instance.
- [ ] Run `python mcp/test_server.py`; expect 13 PASS / 0 FAIL.
- [ ] Add the client config and confirm the `memory-v2` tool group appears.
- [ ] Search, restore a project and archive a branch from the client.

## 2.1 data integrity

- [ ] Edit a message in a synced branch and re-run the sync; no duplicate should
      appear, and the original text should remain in revision history.
- [ ] Soft-delete a message: it disappears from the branch and search; enable
      “Deleted”, restore it and confirm it returns.
- [ ] Try to save an edit with a stale revision; expect a conflict, not an
      overwrite.
- [ ] Load a branch with more than 100 messages; use “Load earlier” and in-branch
      search/jump.
- [ ] Create a backup from the UI and verify `integrity_check` on the file.
- [ ] Export a project as JSON and confirm messages, memories and branches.
- [ ] Run `python tests/test_edit_integrity.py` against a test API.

## Browser extension

Chrome/Edge/Chromium:

- [ ] `chrome://extensions` → Developer mode → Load unpacked.
- [ ] Select the `memory-v2-extension` folder.
- [ ] Check the API URL and token in extension settings.
- [ ] Right-click capture into a new project and an existing project.
- [ ] `mem` + Tab: text, page, URL and default-project commands.
- [ ] Popup: selection and page capture.
- [ ] Check duplicate protection: save the same text twice.

Firefox (experimental):

- [ ] `about:debugging#/runtime/this-firefox` → Load Temporary Add-on.
- [ ] Select `manifest.json` from the Firefox build.
- [ ] Allow access to `127.0.0.1:8002` if prompted.
- [ ] Repeat right-click, `mem` + Tab and popup checks.
- [ ] For permanent install, submit the ZIP to AMO; unsigned XPI is temporary only.

## ARM64 (optional)

- [ ] Build the Docker image on ARM64.
- [ ] Confirm `pymorphy3` and `DAWG2-Python` wheels install; add build
      dependencies if not.
- [ ] Note that the offline installer wheelhouses are x86_64 only.

## What to record

For each failed step, capture:

- OS and version, architecture;
- `python --version`, `docker --version`, `docker compose version`;
- the exact command and the full error;
- the last 50 lines of `logs/api.log`, `logs/error.log` or
  `docker compose logs memory`;
- whether the path contains spaces or non-ASCII characters.

## Safety

Never point a test client at a live or shared Memory instance. Use a separate
dev/test instance with its own port and database, for example
`127.0.0.1:8103`.

## Known limitations

- The Windows installer is an unsigned `.bat` + PowerShell package, not a
  code-signed `.exe`; SmartScreen may warn.
- The Linux installer's systemd path needs a real machine with a user systemd
  session; the nohup fallback is the tested path in containers.
- Firefox build is experimental: temporary load via `about:debugging`, or AMO signing for permanent install.
- `scripts/memory-backup.sh` is POSIX shell; on Windows, copy `data\` while the
  API is stopped or use the SQLite backup API from Python.
- The offline wheelhouses are `cp312` and x86_64; Python 3.13+ and ARM need a
  separate build.
