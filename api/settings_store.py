"""Small key/value settings store for Memory v2.

Values live in the `settings` table so they survive restarts and are visible
to every client. Unknown keys are ignored, invalid values are rejected.
"""

import os
import sqlite3

DEFAULTS = {
    "language": "ru",
    "ai_agent": "none",
    "onboarding_done": "0",
    "triggers_enabled": "1",
    "extension_installed": "0",
}

AI_AGENTS = ["none", "opencode", "claude", "cursor", "other"]
LANGUAGES = ["ru", "en"]
BOOLEAN_KEYS = {"onboarding_done", "triggers_enabled", "extension_installed"}


def ensure_schema(connection):
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )


def _coerce(key, value):
    if key in BOOLEAN_KEYS:
        return "1" if str(value).strip().lower() in {"1", "true", "yes", "on"} else "0"
    if key == "language":
        if value not in LANGUAGES:
            raise ValueError("Unsupported language: %s" % value)
        return value
    if key == "ai_agent":
        if value not in AI_AGENTS:
            raise ValueError("Unsupported ai_agent: %s" % value)
        return value
    return str(value)


def get_settings(connection):
    rows = connection.execute("SELECT key, value FROM settings").fetchall()
    data = dict(DEFAULTS)
    present = set()
    for row in rows:
        key = row["key"] if isinstance(row, sqlite3.Row) else row[0]
        value = row["value"] if isinstance(row, sqlite3.Row) else row[1]
        data[key] = value
        present.add(key)

    env_language = os.environ.get("MEMORY_LANGUAGE", "").strip().lower()
    if "language" not in present and env_language in LANGUAGES:
        data["language"] = env_language
    data["onboarding_done"] = data["onboarding_done"] == "1"
    data["triggers_enabled"] = data["triggers_enabled"] == "1"
    for key in BOOLEAN_KEYS:
        value = data.get(key, DEFAULTS.get(key, "0"))
        data[key] = str(value).strip().lower() in {"1", "true", "yes", "on"}
    return data


def update_settings(connection, values):
    for key, value in values.items():
        if key not in DEFAULTS or value is None:
            continue
        connection.execute(
            """
            INSERT INTO settings (key, value, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(key) DO UPDATE SET
                value = excluded.value,
                updated_at = CURRENT_TIMESTAMP
            """,
            (key, _coerce(key, value)),
        )
    connection.commit()
    return get_settings(connection)
