# Offline installers

Two self-contained packages are attached to each GitHub release:

```text
MemoryV2-v2.1.0-alpha.4-Windows-x64.zip
MemoryV2-v2.1.0-alpha.4-Linux-x64.zip
```

Both include the application, Python dependencies and the browser extension.
No internet connection is required during installation.

## Windows

### Requirements

- Windows 10/11 x64.
- About 150 MB free space.
- No administrator rights: the app installs into the current user profile.

### Install

1. Extract the ZIP.
2. Run `windows\install-memory.bat`.
3. Wait for “Установка завершена” / “Installation complete”.
4. The app opens at `http://127.0.0.1:8002/ui/`.

The installer opens a **status window** with the current stage and percentage.
It reads `logs\install-status.json`, which is updated at every step. The window
also offers “Open log” and “Open Memory”; the log is never hidden from the user.

The installer:

- finds Python 3.12 or silently installs the bundled per-user copy;
- creates `.venv` and installs all wheels offline;
- creates `data\memory_v2.db`;
- creates the Scheduled Task **MemoryV2 API** (at logon, no PowerShell/cmd in the
  task action);
- creates the desktop shortcuts **Memory v2** and
  **Memory v2 - расширение Chrome**;
- copies the browser extension to `<install>\extension`;
- saves `logs\install.log`, `startup.log`, `api.log`, `error.log`.

### Options

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File install-memory.ps1 `
  -InstallDir D:\MemoryV2 -Port 8002 -ListenHost 127.0.0.1 `
  -Language ru -NoAutostart -NoShortcut -NoOpen
```

| Option | Meaning |
|---|---|
| `-InstallDir <path>` | Install directory (default `%LOCALAPPDATA%\MemoryV2`) |
| `-Port <n>` | API port (default `8002`) |
| `-ListenHost <addr>` | Bind address (default `127.0.0.1`) |
| `-Language ru\|en` | UI language; otherwise detected and confirmed |
| `-NoAutostart` | Do not create the Scheduled Task |
| `-NoShortcut` | Do not create desktop shortcuts |
| `-NoOpen` | Do not open the browser |

### Update

Run the new installer over the existing installation. The code is updated;
`data\` and `.env` are preserved.

### Uninstall

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File uninstall-memory.ps1
```

Before removal, the uninstaller lists projects and asks which ones to export as
separate `.txt` files. Non-interactive options:

```powershell
-ExportDir <path>        # export directory
-ProjectSelection all    # all, none, or 1,2
-NoExport                # remove without export
-ExportOnly              # export only, keep the installation
-RemoveData              # also remove the data directory
```

### SmartScreen / antivirus

The package is not code-signed. Windows SmartScreen may warn about an unknown
publisher; that is expected for this alpha. The autostart task uses
`pythonw.exe` directly, without PowerShell, `cmd.exe`, hidden windows or
`-ExecutionPolicy Bypass`. If a third-party antivirus still warns, add the
installation directory to its exclusions.

## Linux

### Requirements

- Linux x86_64, glibc 2.17+.
- Python 3.12 with `venv` (the installer can try apt/dnf/yum/pacman/zypper if it
  is missing; that may require sudo and internet for OS packages).
- About 150 MB free space.

### Install

```sh
bash linux/install.sh
```

The terminal shows `[stage/9]` progress and writes
`<install>/logs/install-status.json`. Use `MEMORY_OFFLINE=1` when the machine has
no network: if Python 3.12 is missing, the installer stops with a clear message
instead of trying apt/dnf. If Python 3.12 is present, the rest is fully offline.

Default install directory: `~/.local/share/memoryv2`. Default port: `8002`.
The installer copies the app, creates `.venv`, installs the bundled wheels
offline, initializes the database, and starts a **user** systemd service
`memory-v2`. If a user systemd session is unavailable, it falls back to `nohup`
and writes `<install>/memory-v2.pid`.

### Options

```sh
MEMORY_INSTALL_DIR=/opt/memoryv2 \
MEMORY_PORT=8002 \
MEMORY_HOST=127.0.0.1 \
MEMORY_LANGUAGE=ru \
bash linux/install.sh
```

| Variable | Meaning |
|---|---|
| `MEMORY_INSTALL_DIR` | Install directory |
| `MEMORY_PORT` | API port |
| `MEMORY_HOST` | Bind address |
| `MEMORY_LANGUAGE` | `ru` or `en`; otherwise detected |

### Headless server

```sh
MEMORY_HOST=0.0.0.0 MEMORY_API_TOKEN='long-random-secret' bash linux/install.sh
```

Open `http://<server-ip>:8002/ui/` from another device. Without a token,
non-local clients receive `401`; use a reverse proxy with HTTPS for untrusted
networks. Do not expose an unauthenticated instance to the internet.

### Service

```sh
systemctl --user status memory-v2
systemctl --user restart memory-v2
systemctl --user disable --now memory-v2
```

If systemd is unavailable:

```sh
kill "$(cat <install>/memory-v2.pid)"
```

### Uninstall

```sh
bash uninstall.sh
```

The uninstaller exports selected projects as separate `.txt` files, then removes
the service and application files. Non-interactive options:

```sh
MEMORY_EXPORT_PROJECTS=all bash uninstall.sh
MEMORY_EXPORT_PROJECTS=1,3 MEMORY_EXPORT_DIR=~/backup bash uninstall.sh
MEMORY_EXPORT=skip bash uninstall.sh
bash uninstall.sh --remove-data
```

## Browser extension

The extension is inside both installers as `extension/` (and inside
`payload/app/extension`). Standalone packages are also attached to the release:

```text
MemoryV2-v2.1.0-alpha.4-browser-extension.zip   # Chrome/Edge/Chromium
MemoryV2-v2.1.0-alpha.4-firefox-extension.zip   # Firefox
```

Chrome/Edge: `chrome://extensions` → Developer mode → Load unpacked → select the
`memory-v2-extension` folder.

Firefox: unzip, then `about:debugging#/runtime/this-firefox` → Load Temporary
Add-on → select `manifest.json`. Permanent installation requires AMO signing.

See [`extension/README.md`](../extension/README.md).

## Integrity

Each release includes:

- `SHA256SUMS.txt` for every file in the unpacked installer tree;
- `MemoryV2-ARCHIVES.sha256` for the two ZIPs;
- `SHA256SUMS` for the release assets.

Windows:

```powershell
Get-FileHash .\MemoryV2-v2.1.0-alpha.4-Windows-x64.zip -Algorithm SHA256
```

Linux:

```sh
sha256sum -c SHA256SUMS.txt
```

## Known limitations

- Windows installer is unsigned; SmartScreen may warn.
- The Linux systemd path requires a real user systemd session; the nohup
  fallback is used in containers.
- Wheelhouses are `cp312` x86_64; Python 3.13+ and ARM need a separate build.
- Firefox build is experimental: temporary load via `about:debugging`, or AMO signing for permanent install.
