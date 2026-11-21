# Offline installers — source scripts

These are the scripts shipped inside the release assets:

- `windows/install-memory.ps1` — console installer with `install-status.json`;
- `windows/install-memory-gui.ps1` — WinForms status window;
- `windows/install-memory.bat` — launcher;
- `linux/install.sh` — staged offline installer;
- `linux/uninstall.sh` — export + removal.

The release build adds `payload/app` (the application tree) and `payload/wheels`
(the offline wheelhouse) next to these scripts. Those binary payloads are not
committed to git; they are attached as release assets.

The Windows installer requires the bundled `python-3.12.10-amd64.exe` in
`payload/`. The Linux installer requires Python 3.12 and the `cp312` x86_64
wheelhouse.
