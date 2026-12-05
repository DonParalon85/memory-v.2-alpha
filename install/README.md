# Installers

There are two installation paths.

## End users: offline installers

Download the latest release assets:

```text
MemoryV2-v2.1.0-alpha.2-Windows-x64.zip
MemoryV2-v2.1.0-alpha.2-Linux-x64.zip
```

They include Python 3.12, all wheels and the browser extension. No internet is
needed. See [`docs/installers.md`](../docs/installers.md).

Note: the installer archives are built from `2.1.0-alpha.2`. The MCP server
package (`memory-v2-mcp` on PyPI) is versioned and released separately.

## Developers: Docker or venv

- Windows: `install\windows\install.bat` (Docker Desktop; offers `winget` if
  Docker is missing).
- Linux: `install/linux/install.sh` (Docker Compose if available, otherwise a
  local venv).
- Manual: `docker compose up -d --build` or the venv commands in the main
  README.

The offline installer sources are assembled from the application tree in this
repository plus a wheelhouse and the bundled Python installer. Those large
binary payloads are distributed as release assets, not committed to git.

## Offline installer sources

The scripts shipped inside the Windows/Linux release assets are in
[`install/offline/`](offline/README.md). The binary payloads (app, wheelhouse,
Python installer) are attached as release assets, not committed to git.
