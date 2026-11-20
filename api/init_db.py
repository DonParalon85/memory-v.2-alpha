#!/usr/bin/env python3
"""Create a fresh Memory v2 database from migrations/schema.sql if needed."""

import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.expanduser(os.environ.get("MEMORY_DB", os.path.join(ROOT, "data", "memory_v2.db")))
SCHEMA = os.path.expanduser(
    os.environ.get("MEMORY_SCHEMA", os.path.join(ROOT, "migrations", "schema.sql"))
)

parent = os.path.dirname(DB)
if parent:
    os.makedirs(parent, exist_ok=True)

con = sqlite3.connect(DB)
try:
    existing = con.execute(
        "select name from sqlite_master where type = 'table' and name = 'projects'"
    ).fetchone()
    if existing:
        print("database already initialized:", DB)
    else:
        with open(SCHEMA, encoding="utf-8") as handle:
            con.executescript(handle.read())
        con.commit()
        print("initialized:", DB)
finally:
    con.close()
