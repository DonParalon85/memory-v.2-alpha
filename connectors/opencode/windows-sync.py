#!/usr/bin/env python3
"""Append active OpenCode sessions to Memory v2 on Windows (no Docker).

The upstream connector shells out to `docker exec opencode ...`. On a native
Windows install there is no container: OpenCode desktop keeps its history in
a SQLite file. This script reads that file read-only, extracts user/assistant
messages, redacts obvious secrets and posts them to
`POST /conversations/archive`.

The archive endpoint is idempotent, so running this every 15 minutes only
appends new messages. Sessions are keyed by `external_id = opencode:<id>`.

Environment:
  MEMORY_API                  default http://127.0.0.1:8002
  MEMORY_API_TOKEN            optional bearer token
  MEMORY_PROJECT_ID           default 2
  OPENCODE_DB                 default %USERPROFILE%\\.local\\share\\opencode\\opencode.db
  OPENCODE_SYNC_DIRS          ';'-separated directories to include (default: current dir)
  OPENCODE_SYNC_ACTIVE_SECONDS default 21600 (6h)
  OPENCODE_SYNC_SESSION_ID    sync only this session (optional)
  OPENCODE_SYNC_LOG           default <project>\\logs\\opencode-sync.log
  OPENCODE_SYNC_STATE         default <project>\\data\\.opencode-sync-state.json
"""

import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

API = os.environ.get("MEMORY_API", "http://127.0.0.1:8002").rstrip("/")
TOKEN = os.environ.get("MEMORY_API_TOKEN", "").strip()
PROJECT_ID = int(os.environ.get("MEMORY_PROJECT_ID", "2"))
DB_FILE = os.environ.get(
    "OPENCODE_DB",
    os.path.join(os.path.expanduser("~"), ".local", "share", "opencode", "opencode.db"),
)
ACTIVE_SECONDS = int(os.environ.get("OPENCODE_SYNC_ACTIVE_SECONDS", str(6 * 3600)))
ONLY_SESSION = os.environ.get("OPENCODE_SYNC_SESSION_ID", "").strip()
DIRS = [
    os.path.normcase(os.path.normpath(item.strip()))
    for item in os.environ.get("OPENCODE_SYNC_DIRS", os.getcwd()).split(";")
    if item.strip()
]
LOG_FILE = os.environ.get(
    "OPENCODE_SYNC_LOG", os.path.join(PROJECT_ROOT, "logs", "opencode-sync.log")
)
STATE_FILE = os.environ.get(
    "OPENCODE_SYNC_STATE",
    os.path.join(PROJECT_ROOT, "data", ".opencode-sync-state.json"),
)


def log(message):
    line = datetime.now(timezone.utc).isoformat(timespec="seconds") + " " + message
    try:
        os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
    except OSError:
        pass
    print(line, flush=True)


def connect():
    uri = "file:" + DB_FILE.replace("\\", "/").replace(" ", "%20") + "?mode=ro"
    return sqlite3.connect(uri, uri=True, timeout=10)


def tool_target(part):
    state = part.get("state") or {}
    payload = state.get("input") or {}
    for key in ("filePath", "path", "command", "pattern", "url"):
        value = payload.get(key)
        if isinstance(value, str) and value:
            return value.replace("\n", " ")[:200]
    return ""


def redact(text):
    text = re.sub(r"sk-[A-Za-z0-9_-]{8,}", "[REDACTED_API_KEY]", text)
    text = re.sub(
        r"(?i)((?:API_KEY|TOKEN|SECRET|PASSWORD|PASSWD|PRIVATE_KEY)[A-Z0-9_]*\s*[=:]\s*)(\S+)",
        r"\1[REDACTED]",
        text,
    )
    return text


def messages_for(connection, session_id):
    rows = connection.execute(
        "select type, data from session_message where session_id = ? order by seq",
        (session_id,),
    ).fetchall()

    result = []
    for kind, raw in rows:
        if kind not in ("user", "assistant"):
            continue
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            continue

        if kind == "user":
            content = str(data.get("text") or "")
        else:
            chunks = []
            for part in data.get("content") or []:
                ptype = part.get("type")
                if ptype == "text":
                    chunks.append(str(part.get("text") or ""))
                elif ptype == "tool":
                    name = part.get("name") or "tool"
                    target = tool_target(part)
                    chunks.append("[tool] " + name + (": " + target if target else ""))
            content = "\n\n".join(chunk for chunk in chunks if chunk.strip())

        content = redact(content).strip()
        if content:
            result.append({"role": kind, "content": content})
    return result


def post_archive(payload):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if TOKEN:
        headers["Authorization"] = "Bearer " + TOKEN
    request = urllib.request.Request(
        API + "/conversations/archive", data=data, headers=headers, method="POST"
    )
    with urllib.request.urlopen(request, timeout=180) as response:
        return json.loads(response.read().decode("utf-8"))


def load_state():
    try:
        with open(STATE_FILE, encoding="utf-8") as handle:
            state = json.load(handle)
        sessions = state.get("sessions")
        return sessions if isinstance(sessions, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(state):
    try:
        os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
        with open(STATE_FILE, "w", encoding="utf-8") as handle:
            json.dump({"sessions": state, "at": int(time.time())}, handle)
    except OSError as error:
        log("state save failed: " + str(error))


def in_scope(directory):
    if not directory:
        return False
    path = os.path.normcase(os.path.normpath(directory.replace("/", "\\")))
    return any(path == base or path.startswith(base + "\\") for base in DIRS)


def main():
    if not os.path.exists(DB_FILE):
        log("no opencode database at " + DB_FILE)
        return 0

    now_ms = int(time.time() * 1000)
    cutoff = now_ms - ACTIVE_SECONDS * 1000
    connection = connect()
    try:
        sessions = connection.execute(
            "select id, title, directory, time_updated from session_v2 "
            "where time_updated >= ? order by time_updated desc",
            (cutoff,),
        ).fetchall()

        candidates = [row for row in sessions if in_scope(row[2])]
        if ONLY_SESSION:
            candidates = [row for row in candidates if row[0] == ONLY_SESSION]

        if not candidates:
            log("no active sessions in scope")
            return 0

        state = load_state()
        for session_id, title, _directory, updated in candidates:
            if state.get(session_id) == updated:
                continue
            messages = messages_for(connection, session_id)
            if not messages:
                continue
            payload = {
                "project_id": PROJECT_ID,
                "title": title or ("OpenCode — " + session_id),
                "source": "opencode",
                "external_id": "opencode:" + session_id,
                "messages": messages,
            }
            try:
                result = post_archive(payload)
            except urllib.error.HTTPError as error:
                body = error.read().decode("utf-8", "replace")[:300]
                log("session=%s http=%s %s" % (session_id, error.code, body))
                continue
            except urllib.error.URLError as error:
                log("session=%s api unreachable: %s" % (session_id, error.reason))
                continue
            state[session_id] = updated
            log(
                "session=%s status=%s added=%s skipped=%s messages=%s"
                % (
                    session_id,
                    result.get("status"),
                    result.get("added_messages"),
                    result.get("skipped_messages"),
                    len(messages),
                )
            )
        save_state(state)
    finally:
        connection.close()
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    sys.exit(main())
