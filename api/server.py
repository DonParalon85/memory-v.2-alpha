"""Native entrypoint for Memory v2.

Used by the Docker image and by the native Windows install.
"""

import logging
import os

import uvicorn

from app_v2 import app
from logging_setup import setup_logging

if __name__ == "__main__":
    directory = setup_logging()
    logging.getLogger("memory.server").info(
        "Memory API starting on %s:%s (db=%s, logs=%s)",
        os.environ.get("MEMORY_HOST", "127.0.0.1"),
        os.environ.get("MEMORY_PORT", "8002"),
        os.environ.get("MEMORY_DB", "(default)"),
        directory,
    )
    uvicorn.run(
        app,
        host=os.environ.get("MEMORY_HOST", "127.0.0.1"),
        port=int(os.environ.get("MEMORY_PORT", "8002")),
        log_config=None,
    )
