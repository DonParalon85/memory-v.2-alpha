#!/usr/bin/env python3
"""Three calls against the Memory v2 API, no dependencies.

1. Store a durable fact.
2. Find it by text.
3. Restore a whole project context (memories + conversation branches).

Run:

    MEMORY_API=http://127.0.0.1:8002 python3 examples/api_three_calls.py

Optional: MEMORY_API_TOKEN for a non-loopback instance.
"""

from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request

API = os.environ.get("MEMORY_API", "http://127.0.0.1:8002").rstrip("/")
TOKEN = os.environ.get("MEMORY_API_TOKEN", "").strip()


def call(method: str, path: str, payload: dict | None = None) -> dict:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload else None
    headers = {"Content-Type": "application/json"} if body else {}
    if TOKEN:
        headers["Authorization"] = "Bearer " + TOKEN
    request = urllib.request.Request(API + path, data=body, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8") or "{}")


def main() -> None:
    print("health:", call("GET", "/health").get("status"))

    # 0. A project to hold the facts.
    projects = call("GET", "/projects").get("projects", [])
    project = next((p for p in projects if p["name"] == "Tinariox demo"), None)
    if project is None:
        project = call("POST", "/projects", {
            "name": "Tinariox demo",
            "description": "Integration sample: memory layer for an assistant",
        })
        print("created project:", project["id"])
    project_id = project["id"]

    # 1. Store a durable fact.
    fact = call("POST", "/memories/upsert", {
        "project_id": project_id,
        "type": "decision",
        "content": "Assistant memory lives in a single SQLite file, no cloud account.",
        "importance": 8,
        "confidence": 9,
    })
    print("stored memory:", fact.get("id") or fact)

    # 2. Find it by text.
    found = call("GET", "/memories/search?" + urllib.parse.urlencode({
        "q": "SQLite",
        "project_id": project_id,
        "limit": 5,
    }))
    items = found.get("results") or found.get("memories") or []
    print("search hits:", len(items))
    for item in items[:3]:
        print("  -", (item.get("content") or "")[:80])

    # 3. Restore the whole project context.
    context = call("GET", f"/projects/{project_id}/context")
    memories = context.get("memories", [])
    branches = context.get("conversations", context.get("branches", []))
    print(f"project context: {len(memories)} memories, {len(branches)} branches")


if __name__ == "__main__":
    main()
