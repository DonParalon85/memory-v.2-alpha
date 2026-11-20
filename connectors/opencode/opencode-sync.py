#!/usr/bin/env python3
"""Append active OpenCode sessions to Memory v2.

Runs on the host. Uses `docker exec` to query the
OpenCode server and posts each active session's full conversation export to
the Memory API. The archive endpoint is idempotent: existing messages are
skipped, new messages are appended.

One Memory project can contain many conversations (branches). Every
OpenCode session gets its own conversation in the project, keyed by
`external_id = opencode:<sessionID>`.
"""

import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone

CONTAINER = os.environ.get("OPENCODE_CONTAINER", "opencode")
SERVER = os.environ.get("OPENCODE_SERVER", "http://127.0.0.1:4096")
MEMORY_API = os.environ.get("MEMORY_API", "http://127.0.0.1:8002")
TOKEN_FILE = os.environ.get("MEMORY_TOKEN_FILE", os.path.expanduser("~/.config/memory/token"))
ENV_FILE = os.environ.get("OPENCODE_ENV_FILE", os.path.expanduser("~/.config/opencode/.env"))
PROJECT_ID = int(os.environ.get("MEMORY_PROJECT_ID", "1"))
LOG_FILE = os.environ.get("OPENCODE_SYNC_LOG", os.path.expanduser("~/.local/state/memory/opencode-sync.log"))
STATE_FILE = os.environ.get("OPENCODE_SYNC_STATE", os.path.expanduser("~/.local/state/memory/opencode-sync-state.json"))
ACTIVE_SECONDS = int(os.environ.get("OPENCODE_SYNC_ACTIVE_SECONDS", str(6 * 3600)))

TITLES = {}


def log(message):
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as handle:
        handle.write(datetime.now(timezone.utc).isoformat() + " " + message + "\n")
    print(message, file=sys.stderr)


def run(command, timeout=60):
    return subprocess.run(command, capture_output=True, text=True, timeout=timeout)


def opencode_api(path, timeout=180):
    result = run(
        ["docker", "exec", CONTAINER, "opencode", "--server", SERVER, "api", "GET", path],
        timeout=timeout,
    )
    if result.returncode != 0:
        raise RuntimeError("opencode api failed: " + result.stderr.strip()[:400])
    return json.loads(result.stdout)


def read_secrets():
    secrets = []
    try:
        with open(ENV_FILE, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if "=" not in line or line.startswith("#"):
                    continue
                key, value = line.split("=", 1)
                value = value.strip().strip('"')
                if re.search(r"(KEY|TOKEN|SECRET|PASSWORD)", key, re.I) and len(value) >= 6:
                    secrets.append(value)
    except FileNotFoundError:
        pass
    return list(dict.fromkeys(secrets))


def split_pattern(secret):
    return re.compile(r"[\"']{0,2}".join(re.escape(ch) for ch in secret))


def redact(value, secrets):
    text = str(value)
    for secret in secrets:
        text = text.replace(secret, "[REDACTED]")
        text = re.sub(split_pattern(secret), "[REDACTED]", text)
    text = re.sub(r"sk-[\"']{0,4}[A-Za-z0-9_-]{8,}", "[REDACTED_API_KEY]", text)
    text = re.sub(
        r"(?i)((?:API_KEY|TOKEN|SECRET|PASSWORD|PASSWD|PRIVATE_KEY)[A-Z0-9_]*\s*[=:]\s*)(\"[^\"]*\"|\S+)",
        r"\1[REDACTED]",
        text,
    )
    return text


def tool_summary(part):
    name = part.get("name", "tool")
    state = part.get("state") or {}
    payload = state.get("input") or {}
    if name in ("shell", "bash"):
        command = str(payload.get("command", "")).replace("\n", " ")
        return "[tool] " + name + ": " + command[:300]
    for key in ("filePath", "path", "file", "filename"):
        if isinstance(payload.get(key), str):
            return "[tool] " + name + ": " + payload[key]
    return "[tool] " + name


def messages_from_export(export, secrets):
    data = export.get("data", export)
    messages = data.get("messages") if isinstance(data, dict) else data
    messages = sorted(messages, key=lambda item: (item.get("time") or {}).get("created", 0))
    result = []
    for message in messages:
        role = None
        content = ""
        if message.get("type") == "user":
            role = "user"
            content = str(message.get("text", ""))
        elif message.get("type") == "assistant":
            role = "assistant"
            parts = []
            for part in message.get("content") or []:
                if part.get("type") == "text":
                    parts.append(str(part.get("text", "")))
                elif part.get("type") == "tool":
                    parts.append(tool_summary(part))
            content = "\n\n".join(parts)
        content = redact(content, secrets).strip()
        if role and content:
            result.append({"role": role, "content": content})
    return result


def post_archive(payload):
    with open(TOKEN_FILE, encoding="utf-8") as handle:
        token = handle.read().strip()
    request = urllib.request.Request(
        MEMORY_API + "/conversations/archive",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=180) as response:
        return json.loads(response.read().decode("utf-8"))


def load_state():
    try:
        with open(STATE_FILE, encoding="utf-8") as handle:
            state = json.load(handle)
    except Exception:
        state = {}
    sessions = state.get("sessions")
    if not isinstance(sessions, dict):
        sessions = {}
    return sessions


def save_state(sessions):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as handle:
        json.dump({"sessions": sessions, "at": int(time.time())}, handle)


def main():
    now = time.time()
    response = opencode_api("/api/session")
    sessions = response.get("data", response)
    if not isinstance(sessions, list):
        log("session list is not a list")
        return

    candidates = []
    for session in sessions:
        if not isinstance(session, dict):
            continue
        if (session.get("location") or {}).get("directory") != "/":
            continue
        updated = (session.get("time") or {}).get("updated") or 0
        if updated and now - updated / 1000.0 <= ACTIVE_SECONDS:
            candidates.append((updated, session))

    if not candidates:
        log("no active sessions")
        return

    candidates.sort(key=lambda pair: pair[0], reverse=True)
    state = load_state()
    secrets = read_secrets()

    for updated, session in candidates:
        session_id = session.get("id")
        if not session_id:
            continue

        if state.get(session_id) == updated:
            log("no changes for " + session_id)
            continue

        try:
            export = opencode_api("/api/experimental/session/" + session_id + "/export", timeout=240)
            messages = messages_from_export(export, secrets)
            if not messages:
                log("no messages for " + session_id)
                continue

            title = TITLES.get(session_id) or ("OpenCode — " + (session.get("title") or session_id))
            payload = {
                "project_id": PROJECT_ID,
                "title": title,
                "source": "opencode",
                "external_id": "opencode:" + session_id,
                "messages": messages,
            }
            result = post_archive(payload)
            log(
                "session=%s status=%s added=%s skipped=%s count=%s title=%s"
                % (
                    session_id,
                    result.get("status"),
                    result.get("added_messages"),
                    result.get("skipped_messages"),
                    result.get("message_count"),
                    title,
                )
            )
            state[session_id] = updated
            save_state(state)
        except Exception as error:
            log("ERROR session=" + session_id + " " + repr(error))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        log("ERROR " + repr(error))
        sys.exit(1)
