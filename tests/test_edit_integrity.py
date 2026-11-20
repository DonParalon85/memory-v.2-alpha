#!/usr/bin/env python3
"""Regression checks for 2.1 message revisions, soft delete and archive idempotency."""

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = os.environ.get("MEMORY_API", "http://127.0.0.1:8002").rstrip("/")
FAILURES = 0


def check(name, condition, detail=""):
    global FAILURES
    if condition:
        print("PASS", name)
    else:
        FAILURES += 1
        print("FAIL", name, detail)


def request(method, path, data=None):
    body = None if data is None else json.dumps(data).encode("utf-8")
    req = urllib.request.Request(
        BASE + path,
        data=body,
        headers={"Content-Type": "application/json"},
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        raw = error.read().decode("utf-8", "replace")
        try:
            return error.code, json.loads(raw)
        except json.JSONDecodeError:
            return error.code, raw


stamp = str(int(time.time()))
project_id = None
try:
    status, project = request(
        "POST",
        "/projects",
        {"name": "CI integrity " + stamp, "description": "2.1 regression"},
    )
    check("project created", status == 200 and "id" in project, str(project))
    project_id = project["id"]

    messages = [
        {"role": "user", "content": "first original question " + stamp},
        {"role": "assistant", "content": "second unique answer " + stamp},
        {"role": "user", "content": "third message " + stamp},
        {"role": "assistant", "content": "fourth message " + stamp},
        {"role": "user", "content": "fifth message " + stamp},
    ]
    external_id = "ci:integrity:" + stamp
    status, archive = request(
        "POST",
        "/conversations/archive",
        {
            "project_id": project_id,
            "title": "CI integrity branch " + stamp,
            "source": "ci",
            "external_id": external_id,
            "messages": messages,
        },
    )
    check("archive created", status == 200 and archive.get("status") == "created", str(archive))
    conversation_id = archive["conversation_id"]

    status, conversation = request("GET", "/conversations/" + str(conversation_id))
    check("initial message count", status == 200 and conversation.get("total") == 5, str(conversation.get("total")))
    check(
        "source fingerprint present",
        bool(conversation["messages"][0].get("source_fingerprint")),
        str(conversation["messages"][0]),
    )
    first = conversation["messages"][0]

    status, edited = request(
        "PUT",
        "/conversations/%s/messages/%s" % (conversation_id, first["id"]),
        {
            "role": "assistant",
            "content": "first edited question " + stamp,
            "edited_by": "ci",
            "reason": "regression",
            "expected_revision": first["revision"],
        },
    )
    check(
        "edit creates revision 2",
        status == 200 and edited.get("revision") == 2 and edited.get("manual_override") == 1,
        str(edited),
    )

    status, revisions = request(
        "GET",
        "/conversations/%s/messages/%s/revisions" % (conversation_id, first["id"]),
    )
    check(
        "old content kept in revision",
        status == 200
        and len(revisions.get("revisions", [])) == 1
        and revisions["revisions"][0]["content"] == messages[0]["content"],
        str(revisions),
    )

    status, rearchive = request(
        "POST",
        "/conversations/archive",
        {
            "project_id": project_id,
            "title": "CI integrity branch " + stamp,
            "source": "ci",
            "external_id": external_id,
            "messages": messages,
        },
    )
    check(
        "rearchive is idempotent after edit",
        status == 200
        and rearchive.get("added_messages") == 0
        and rearchive.get("message_count") == 5,
        str(rearchive),
    )

    query = urllib.parse.urlencode(
        {"q": "first edited", "include_messages": "true", "project_id": project_id}
    )
    status, search = request("GET", "/memories/search?" + query)
    check("edited content is searchable", status == 200 and search.get("messages_count") == 1, str(search))

    status, conflict = request(
        "PUT",
        "/conversations/%s/messages/%s" % (conversation_id, first["id"]),
        {"content": "conflict", "expected_revision": first["revision"]},
    )
    check("stale revision returns 409", status == 409, str(conflict))

    second = conversation["messages"][1]
    status, deleted = request(
        "DELETE",
        "/conversations/%s/messages/%s" % (conversation_id, second["id"]),
    )
    check("soft delete", status == 200 and deleted.get("soft") is True, str(deleted))

    status, visible = request("GET", "/conversations/" + str(conversation_id))
    status2, with_deleted = request(
        "GET", "/conversations/" + str(conversation_id) + "?include_deleted=true"
    )
    check(
        "deleted message hidden by default",
        status == 200 and status2 == 200
        and len(visible.get("messages", [])) == 4
        and len(with_deleted.get("messages", [])) == 5,
        str((visible.get("total"), with_deleted.get("total"))),
    )

    query = urllib.parse.urlencode(
        {"q": "second unique", "include_messages": "true", "project_id": project_id}
    )
    status, deleted_search = request("GET", "/memories/search?" + query)
    check("deleted message excluded from search", status == 200 and deleted_search.get("messages_count") == 0, str(deleted_search))

    status, restored = request(
        "POST",
        "/conversations/%s/messages/%s/restore" % (conversation_id, second["id"]),
    )
    check("restore", status == 200 and restored.get("deleted_at") is None, str(restored))

    status, page1 = request(
        "GET", "/conversations/%s?limit=2" % conversation_id
    )
    check(
        "pagination page 1",
        status == 200
        and len(page1.get("messages", [])) == 2
        and page1.get("total") == 5
        and page1.get("has_more") is True,
        str(page1),
    )
    status, page2 = request(
        "GET",
        "/conversations/%s?limit=2&before_id=%s"
        % (conversation_id, page1.get("next_before_id")),
    )
    check(
        "pagination page 2",
        status == 200 and len(page2.get("messages", [])) == 2,
        str(page2),
    )

    status, backup = request("POST", "/backup")
    check(
        "backup",
        status == 200
        and backup.get("integrity") == "ok"
        and backup.get("messages") >= 5,
        str(backup),
    )

    status, exported = request("GET", "/projects/%s/export.json" % project_id)
    check(
        "json export",
        status == 200
        and exported.get("schema_version") == "2.1"
        and sum(len(item["messages"]) for item in exported.get("conversations", [])) == 5,
        str(exported.get("schema_version")),
    )
finally:
    if project_id is not None:
        request("DELETE", "/projects/" + str(project_id))

print("RESULT", "PASS" if FAILURES == 0 else "FAIL", "failures=%s" % FAILURES)
sys.exit(0 if FAILURES == 0 else 1)
