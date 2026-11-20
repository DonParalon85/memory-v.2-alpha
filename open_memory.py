#!/usr/bin/env python3
"""Open Memory v2 in the default browser, starting it if necessary.

No PowerShell, no console window: the desktop shortcut runs this file with
pythonw.exe. Pass --no-open to only make sure the API is up.
"""

import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser

BASE_URL = "http://127.0.0.1:8002"
UI_URL = BASE_URL + "/ui/"
TASK_NAME = "MemoryV2 API"


def is_healthy():
    try:
        with urllib.request.urlopen(BASE_URL + "/health", timeout=2) as response:
            return response.status == 200
    except (urllib.error.URLError, OSError):
        return False


def main():
    if not is_healthy():
        subprocess.run(
            ["schtasks.exe", "/Run", "/TN", TASK_NAME],
            capture_output=True,
            timeout=20,
        )
        for _ in range(20):
            time.sleep(0.7)
            if is_healthy():
                break

    if "--no-open" not in sys.argv:
        webbrowser.open(UI_URL)
    return 0


if __name__ == "__main__":
    sys.exit(main())
