#!/usr/bin/env python3
"""End-to-end stdio smoke test for the Memory v2 MCP server.

Run inside the dev Docker image (or a Python env with the MCP SDK):

    MEMORY_API=http://127.0.0.1:8103 python mcp/test_server.py

The test refuses to run against a non-loopback API.
"""

import json
import os
import queue
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request

API = os.environ.get("MEMORY_API", "http://127.0.0.1:8103").rstrip("/")

# Local-only: prevents a dev/test run from writing into a shared database.
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
_host = urllib.parse.urlsplit(API).hostname or ""
if _host not in LOOPBACK_HOSTS:
    print(
        f"REFUSING: MEMORY_API host {_host!r} is not loopback; tests are local-only",
        file=sys.stderr,
    )
    sys.exit(2)

SERVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "server.py")
TEST_EXTERNAL_ID = "demo:mcp:stdio:001"
TEST_FACT = "MCP stdio test fact: the client can write a unique dev memory."
PROJECT_ID = int(os.environ.get("MEMORY_PROJECT_ID", "1"))


def send(process, payload):
    process.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
    process.stdin.flush()


RESPONSES = queue.Queue()


def _reader(process):
    if process.stdout is None:
        RESPONSES.put(None)
        return
    for line in process.stdout:
        RESPONSES.put(line)
    RESPONSES.put(None)


def read_response(request_id, timeout=20):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            line = RESPONSES.get(timeout=max(0.1, deadline - time.time()))
        except queue.Empty:
            break
        if line is None:
            raise RuntimeError("MCP server closed stdout")
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue
        if message.get("id") == request_id:
            return message
    raise TimeoutError("no response for id %s" % request_id)


def rpc(process, request_id, method, params=None):
    payload = {"jsonrpc": "2.0", "id": request_id, "method": method}
    if params is not None:
        payload["params"] = params
    send(process, payload)
    return read_response(request_id)


def result_text(result):
    pieces = []
    for item in result.get("content") or []:
        if item.get("type") == "text":
            pieces.append(item.get("text", ""))
    if not pieces:
        structured = result.get("structuredContent") or result.get("structured_content")
        if structured is not None:
            pieces.append(json.dumps(structured, ensure_ascii=False))
    return "\n".join(pieces)


def call_tool(process, request_id, name, arguments):
    response = rpc(process, request_id, "tools/call", {"name": name, "arguments": arguments})
    if "error" in response:
        return None, response
    return response.get("result", {}), response


def check(condition, label, detail=""):
    if condition:
        print("PASS", label)
        return True
    print("FAIL", label, detail)
    return False


def rest(path, method="GET"):
    request = urllib.request.Request(API + path, method=method)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def cleanup(memory_id):
    """Remove the artifacts this smoke test creates, so the DB stays clean."""
    try:
        listing = rest("/conversations?project_id=%s" % PROJECT_ID)
        for conversation in listing.get("conversations") or []:
            if conversation.get("title") == "MCP stdio smoke test":
                rest("/conversations/%s" % conversation["id"], "DELETE")
    except Exception:
        pass
    if memory_id:
        try:
            rest("/memories/%s" % memory_id, "DELETE")
        except Exception:
            pass


def main():
    env = dict(os.environ)
    env["MEMORY_API"] = API
    env.setdefault("PYTHONUTF8", "1")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    process = subprocess.Popen(
        [sys.executable, SERVER],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        env=env,
    )
    threading.Thread(target=_reader, args=(process,), daemon=True).start()
    failures = 0
    memory_id = None
    try:
        init = rpc(
            process,
            1,
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "memory-v2-stdio-test", "version": "1.0"},
            },
        )
        server_info = (init.get("result") or {}).get("serverInfo") or (init.get("result") or {}).get("server_info") or {}
        failures += 0 if check(init.get("result") is not None, "initialize", str(init)) else 1
        failures += 0 if check(server_info.get("name") == "memory-v2", "serverInfo name", str(server_info)) else 1

        send(process, {"jsonrpc": "2.0", "method": "notifications/initialized"})

        listing = rpc(process, 2, "tools/list", {})
        tools = (listing.get("result") or {}).get("tools") or []
        names = {tool.get("name") for tool in tools}
        expected = {
            "memory_health",
            "memory_list_projects",
            "memory_project_context",
            "memory_search",
            "memory_archive_conversation",
            "memory_upsert",
            "memory_deprecate",
        }
        failures += 0 if check(expected <= names, "tools/list", str(sorted(names))) else 1

        health, raw = call_tool(process, 3, "memory_health", {})
        failures += 0 if check(health and "healthy" in result_text(health), "memory_health", str(raw)) else 1

        projects, raw = call_tool(process, 4, "memory_list_projects", {})
        projects_text = result_text(projects) if projects else ""
        failures += 0 if check(projects and '"id"' in projects_text, "memory_list_projects", str(raw)) else 1

        context, raw = call_tool(process, 5, "memory_project_context", {"project_id": PROJECT_ID})
        context_text = result_text(context) if context else ""
        failures += 0 if check(context and "conversations" in context_text, "memory_project_context", str(raw)) else 1

        search, raw = call_tool(
            process,
            6,
            "memory_search",
            {"query": "memory", "project_id": PROJECT_ID, "include_messages": True, "limit": 5},
        )
        search_text = result_text(search) if search else ""
        failures += 0 if check(search and ("messages" in search_text or "count" in search_text), "memory_search", str(raw)) else 1

        upsert, raw = call_tool(
            process,
            7,
            "memory_upsert",
            {
                "project_id": PROJECT_ID,
                "memory_type": "fact",
                "content": TEST_FACT,
                "importance": 1,
                "confidence": 1,
            },
        )
        failures += 0 if check(upsert and ("created" in result_text(upsert) or "duplicate" in result_text(upsert)), "memory_upsert", str(raw)) else 1

        memory_id = None
        try:
            data = json.loads(result_text(upsert))
            memory_id = (data.get("memory") or {}).get("id") or data.get("id")
        except (TypeError, ValueError):
            pass

        archive, raw = call_tool(
            process,
            8,
            "memory_archive_conversation",
            {
                "project_id": PROJECT_ID,
                "title": "MCP stdio smoke test",
                "external_id": TEST_EXTERNAL_ID,
                "messages": [
                    {"role": "user", "content": "MCP test user message."},
                    {"role": "assistant", "content": "MCP test assistant message."},
                ],
            },
        )
        archive_text = result_text(archive) if archive else ""
        failures += 0 if check(archive and ("created" in archive_text or "unchanged" in archive_text or "appended" in archive_text), "memory_archive_conversation", str(raw)) else 1

        archive2, raw = call_tool(
            process,
            9,
            "memory_archive_conversation",
            {
                "project_id": PROJECT_ID,
                "title": "MCP stdio smoke test",
                "external_id": TEST_EXTERNAL_ID,
                "messages": [
                    {"role": "user", "content": "MCP test user message."},
                    {"role": "assistant", "content": "MCP test assistant message."},
                ],
            },
        )
        second_text = result_text(archive2) if archive2 else ""
        failures += 0 if check(archive2 and "unchanged" in second_text, "archive idempotency", str(raw)) else 1

        deprecated, raw = call_tool(
            process,
            10,
            "memory_deprecate",
            {"memory_id": memory_id} if memory_id else {"memory_id": 0},
        )
        deprecated_text = result_text(deprecated) if deprecated else ""
        failures += 0 if check(deprecated and "deprecated" in deprecated_text, "memory_deprecate", str(raw)) else 1

        bad, raw = call_tool(process, 11, "no_such_tool", {})
        bad_text = result_text(bad) if bad else ""
        bad_is_error = bool(bad and (bad.get("isError") or bad.get("is_error")))
        failures += 0 if check(bad_is_error and "unknown tool" in bad_text.lower(), "unknown tool error", str(raw)) else 1

        missing, raw = call_tool(process, 12, "memory_project_context", {"project_id": 999999})
        missing_text = result_text(missing) if missing else ""
        failures += 0 if check(missing is not None and "error" in missing_text.lower(), "missing project error", str(raw)) else 1

    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
        stderr = process.stderr.read() if process.stderr else ""
        if stderr.strip():
            print("--- server stderr ---", file=sys.stderr)
            print(stderr[-4000:], file=sys.stderr)
        cleanup(memory_id)

    print("RESULT", "PASS" if failures == 0 else "FAIL", "failures=%s" % failures)
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
