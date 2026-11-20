#!/usr/bin/env python3
"""Import a chat transcript from any tool into Memory v2.

Formats: JSON (list of messages, {"messages": [...]}), JSONL, or Markdown/plain
text with role markers ("## user", "User:", "Пользователь:" ...).

Examples:
    python connectors/generic_import.py --file chat.json --project-id 2 ^
        --title "ChatGPT: перенос" --source chatgpt

    python connectors/generic_import.py --file dialog.md --project-id 2
"""

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request

API = os.environ.get("MEMORY_API", "http://127.0.0.1:8002").rstrip("/")
TOKEN = os.environ.get("MEMORY_API_TOKEN", "").strip()

ROLE_MAP = {
    "user": "user",
    "human": "user",
    "пользователь": "user",
    "assistant": "assistant",
    "ai": "assistant",
    "bot": "assistant",
    "model": "assistant",
    "ассистент": "assistant",
}

ROLE_LINE = re.compile(
    r"^\s*(?:#{1,6}\s*)?(?:\*\*)?"
    r"(user|assistant|human|ai|bot|model|пользователь|ассистент)"
    r"(?:\*\*)?\s*(?::|—|-|)\s*(.*)$",
    re.IGNORECASE,
)


def redact(text):
    text = re.sub(r"sk-[A-Za-z0-9_-]{8,}", "[REDACTED_API_KEY]", text)
    text = re.sub(
        r"(?i)((?:API_KEY|TOKEN|SECRET|PASSWORD|PASSWD)[A-Z0-9_]*\s*[=:]\s*)(\S+)",
        r"\1[REDACTED]",
        text,
    )
    return text


def normalize_role(value):
    return ROLE_MAP.get(str(value or "").strip().casefold())


def from_items(items):
    result = []
    for item in items:
        if not isinstance(item, dict):
            continue
        role = normalize_role(
            item.get("role") or item.get("author") or item.get("from") or item.get("speaker")
        )
        content = item.get("content") or item.get("text") or item.get("message") or ""
        if isinstance(content, list):
            content = "\n".join(
                str(part.get("text", "")) if isinstance(part, dict) else str(part)
                for part in content
            )
        content = redact(str(content)).strip()
        if role and content:
            result.append({"role": role, "content": content})
    return result


def parse_json(text):
    data = json.loads(text)
    if isinstance(data, list):
        return from_items(data)
    if isinstance(data, dict):
        for key in ("messages", "conversation", "chat", "data", "items"):
            value = data.get(key)
            if isinstance(value, list):
                return from_items(value)
            if isinstance(value, dict) and isinstance(value.get("messages"), list):
                return from_items(value["messages"])
    raise SystemExit("Unsupported JSON shape: expected a message list")


def parse_jsonl(text):
    items = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            items.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return from_items(items)


def parse_text(text):
    result = []
    role = None
    buffer = []

    def flush():
        if role and buffer:
            content = redact("\n".join(buffer)).strip()
            if content:
                result.append({"role": role, "content": content})

    for line in text.splitlines():
        match = ROLE_LINE.match(line)
        if match and match.group(1).casefold() in ROLE_MAP:
            flush()
            role = ROLE_MAP[match.group(1).casefold()]
            buffer = [match.group(2)] if match.group(2).strip() else []
        elif role:
            buffer.append(line)
    flush()
    return result


def detect(path, text):
    suffix = os.path.splitext(path)[1].lower()
    if suffix == ".jsonl" or suffix == ".ndjson":
        return parse_jsonl(text)
    if suffix == ".json":
        return parse_json(text)
    return parse_text(text)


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


def main():
    parser = argparse.ArgumentParser(description="Import a chat transcript into Memory v2")
    parser.add_argument("--file", required=True, help="transcript file (json/jsonl/md/txt)")
    parser.add_argument("--project-id", type=int, default=int(os.environ.get("MEMORY_PROJECT_ID", "2")))
    parser.add_argument("--title", help="conversation title (default: file name)")
    parser.add_argument("--source", default="import", help="source label")
    parser.add_argument("--external-id", help="stable id for idempotent re-imports")
    parser.add_argument("--dry-run", action="store_true", help="parse only, do not send")
    args = parser.parse_args()

    if not os.path.exists(args.file):
        raise SystemExit("File not found: " + args.file)

    with open(args.file, encoding="utf-8", errors="replace") as handle:
        text = handle.read()

    messages = detect(args.file, text)
    if not messages:
        raise SystemExit("No user/assistant messages found")

    title = args.title or os.path.splitext(os.path.basename(args.file))[0]
    external_id = args.external_id or (
        "import:" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
    )

    summary = {
        "file": args.file,
        "messages": len(messages),
        "title": title,
        "external_id": external_id,
    }

    if args.dry_run:
        summary["preview"] = messages[:2]
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    try:
        result = post_archive(
            {
                "project_id": args.project_id,
                "title": title,
                "source": args.source,
                "external_id": external_id,
                "messages": messages,
            }
        )
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", "replace")[:400]
        raise SystemExit(f"API error {error.code}: {body}")
    except urllib.error.URLError as error:
        raise SystemExit(f"API unreachable at {API}: {error.reason}")

    summary.update(
        {
            "status": result.get("status"),
            "added_messages": result.get("added_messages"),
            "skipped_messages": result.get("skipped_messages"),
        }
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    sys.exit(main())
