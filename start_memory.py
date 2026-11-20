#!/usr/bin/env python3
"""Start Memory API v2 silently (no console, no PowerShell).

Used by the Windows logon task "MemoryV2 API" and by open_memory.py.
Reads .env, initialises the database if needed and runs uvicorn in-process.
Startup details and failures go to logs/startup.log.
"""

import os
import socket
import subprocess
import sys
import traceback
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOG_DIR = ROOT / "logs"
LOG_DIR.mkdir(exist_ok=True)
STARTUP_LOG = LOG_DIR / "startup.log"


def log(message, level="INFO"):
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {level:<5} {message}"
    try:
        with open(STARTUP_LOG, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
    except OSError:
        pass


def load_env(path):
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key and value:
            os.environ.setdefault(key, value)


def absolute(value, default_name):
    path = Path(value or default_name).expanduser()
    return path if path.is_absolute() else (ROOT / path)


def port_is_open(host, port):
    try:
        with socket.create_connection((host, port), timeout=1.0):
            return True
    except OSError:
        return False


def main():
    load_env(ROOT / ".env")
    os.environ.setdefault("PYTHONUTF8", "1")
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

    host = os.environ.get("MEMORY_HOST", "127.0.0.1")
    port = int(os.environ.get("MEMORY_PORT", "8002"))
    os.environ["MEMORY_DB"] = str(absolute(os.environ.get("MEMORY_DB"), "data/memory_v2.db"))
    os.environ["MEMORY_SCHEMA"] = str(
        absolute(os.environ.get("MEMORY_SCHEMA"), "migrations/schema.sql")
    )
    os.environ["MEMORY_LOG_DIR"] = str(LOG_DIR)

    if port_is_open(host, port):
        log(f"API already listens on {host}:{port} — second instance skipped")
        return 0

    log(f"Starting Memory API v2 on {host}:{port}, db={os.environ['MEMORY_DB']}")

    try:
        result = subprocess.run(
            [sys.executable, str(ROOT / "api" / "init_db.py")],
            capture_output=True,
            text=True,
            timeout=180,
            encoding="utf-8",
            errors="replace",
        )
        for line in (result.stdout or "").splitlines():
            if line.strip():
                log(f"init_db: {line.strip()}")
        if result.returncode != 0:
            log("init_db failed: " + (result.stderr or "").strip(), "ERROR")
            return result.returncode
    except Exception:
        log("init_db crashed:\n" + traceback.format_exc(), "ERROR")
        return 1

    sys.path.insert(0, str(ROOT / "api"))
    import logging

    import uvicorn

    from app_v2 import app
    from logging_setup import setup_logging

    directory = setup_logging()
    logging.getLogger("memory.server").info(
        "Memory API starting on %s:%s (db=%s, logs=%s)", host, port, os.environ["MEMORY_DB"], directory
    )
    log(f"Ready: http://{host}:{port}/docs and http://{host}:{port}/ui/")

    try:
        uvicorn.run(app, host=host, port=port, log_config=None)
    except Exception:
        log("API crashed:\n" + traceback.format_exc(), "ERROR")
        return 1
    log("API stopped")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        log("launcher crashed:\n" + traceback.format_exc(), "ERROR")
        sys.exit(1)
