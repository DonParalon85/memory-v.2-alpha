"""File logging for the Memory API.

Writes two rotating logs next to the project:

  logs/api.log    — everything from INFO up
  logs/error.log  — ERROR and above, with tracebacks

Set MEMORY_LOG_DIR to override the location.
"""

import logging
import os
from logging.handlers import RotatingFileHandler

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_FORMAT = "%(asctime)s %(levelname)-8s %(name)s: %(message)s"

MAX_BYTES = 5 * 1024 * 1024
BACKUP_COUNT = 3


def log_dir():
    return os.path.abspath(
        os.environ.get("MEMORY_LOG_DIR") or os.path.join(PROJECT_ROOT, "logs")
    )


def setup_logging(target_dir=None):
    directory = os.path.abspath(target_dir or log_dir())
    os.makedirs(directory, exist_ok=True)

    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for handler in list(root.handlers):
        root.removeHandler(handler)

    formatter = logging.Formatter(LOG_FORMAT)

    all_handler = RotatingFileHandler(
        os.path.join(directory, "api.log"),
        maxBytes=MAX_BYTES,
        backupCount=BACKUP_COUNT,
        encoding="utf-8",
    )
    all_handler.setLevel(logging.INFO)

    error_handler = RotatingFileHandler(
        os.path.join(directory, "error.log"),
        maxBytes=MAX_BYTES,
        backupCount=BACKUP_COUNT,
        encoding="utf-8",
    )
    error_handler.setLevel(logging.ERROR)

    console = logging.StreamHandler()
    console.setLevel(logging.INFO)

    for handler in (all_handler, error_handler, console):
        handler.setFormatter(formatter)
        root.addHandler(handler)

    return directory
