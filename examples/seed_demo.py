#!/usr/bin/env python3
"""Seed a small, realistic demo project in Memory v2.

The conversation is fictional and contains no personal data. It exercises
projects, conversation archiving, branch-like separate conversations,
memories and the deprecated/superseded flow.
"""

import json
import os
import sys
import urllib.error
import urllib.request

API = os.environ.get("MEMORY_API", "http://127.0.0.1:8002").rstrip("/")
TOKEN = os.environ.get("MEMORY_API_TOKEN", "").strip()
PROJECT_NAME = "Demo / FastAPI Support"

MAIN_TITLE = "Demo / FastAPI async session debugging"
ALT_TITLE = "Demo / FastAPI alternative: sync session in threadpool"


def call(method, path, payload=None):
    body = None
    headers = {}
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if TOKEN:
        headers["Authorization"] = "Bearer " + TOKEN

    request = urllib.request.Request(API + path, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.loads(response.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as error:
        text = error.read().decode("utf-8")
        try:
            data = json.loads(text)
        except Exception:
            data = {"detail": text}
        return error.code, data


def ensure_project():
    status, data = call("GET", "/projects")
    if status != 200:
        raise RuntimeError("cannot list projects: %s %s" % (status, data))
    for project in data.get("projects", []):
        if project.get("name") == PROJECT_NAME:
            return project
    status, project = call(
        "POST",
        "/projects",
        {
            "name": PROJECT_NAME,
            "description": "Fictional FastAPI support case used by the Memory v2 demo seed.",
        },
    )
    if status not in (200, 201):
        raise RuntimeError("cannot create project: %s %s" % (status, project))
    return project


def archive(project_id, external_id, title, messages):
    status, data = call(
        "POST",
        "/conversations/archive",
        {
            "project_id": project_id,
            "title": title,
            "source": "demo",
            "external_id": external_id,
            "messages": messages,
        },
    )
    if status != 200:
        raise RuntimeError("cannot archive %s: %s %s" % (external_id, status, data))
    return data


def upsert(project_id, memory_type, content, importance=7, confidence=10):
    status, data = call(
        "POST",
        "/memories/upsert",
        {
            "project_id": project_id,
            "type": memory_type,
            "content": content,
            "source": "demo",
            "importance": importance,
            "confidence": confidence,
        },
    )
    if status != 200:
        raise RuntimeError("cannot upsert memory: %s %s" % (status, data))
    return data["memory"]


def main():
    project = ensure_project()
    project_id = project["id"]
    print("project:", project_id, project["name"])

    main_messages = [
        {
            "role": "user",
            "content": (
                "I have a small FastAPI service. After switching the users repository to "
                "SQLAlchemy 2.0 I get a 500 from GET /users. The traceback ends with "
                "`MissingGreenlet: greenlet_spawn has not been called; can't call await_only() here`."
            ),
        },
        {
            "role": "assistant",
            "content": (
                "That error usually means a lazy relationship is being loaded outside an async "
                "context. Are you using `AsyncSession` or a sync `Session` in the endpoint?"
            ),
        },
        {
            "role": "user",
            "content": (
                "Sync `SessionLocal`, injected through a dependency. The endpoint is `async def`, "
                "and the response model touches `user.orders`."
            ),
        },
        {
            "role": "assistant",
            "content": (
                "A sync Session can work in `def` endpoints because FastAPI runs them in a "
                "threadpool. In `async def` it blocks the event loop and lazy loading can "
                "trigger `MissingGreenlet`. Move to `AsyncSession` + `async_sessionmaker`, "
                "one session per request, and await every query."
            ),
        },
        {
            "role": "user",
            "content": "Switched to AsyncSession. `await session.execute(select(User))` works, but `user.orders` still fails.",
        },
        {
            "role": "assistant",
            "content": (
                "Lazy loading is still lazy. Use `selectinload(User.orders)` in the query, or set "
                "`lazy=\"selectin\"` on the relationship. Do not touch relationships after the "
                "session closes; serialize inside the request scope."
            ),
        },
        {
            "role": "user",
            "content": "Added `selectinload(User.orders)` and the endpoint is green. What about schema changes?",
        },
        {
            "role": "assistant",
            "content": (
                "Use Alembic. Generate a migration from the model change, review the SQL, run it "
                "in CI on a copy, then apply it in production. Do not hand-edit the production "
                "schema and do not rely on `create_all` outside tests."
            ),
        },
        {
            "role": "user",
            "content": "Good. I will add a regression test for the endpoint and the orders payload.",
        },
        {
            "role": "assistant",
            "content": (
                "Use `httpx.AsyncClient` with the ASGI app and a test database. Insert a user with "
                "two orders, call `/users/{id}`, and assert both the status code and the nested "
                "orders array. That catches both the MissingGreenlet and the selectinload regression."
            ),
        },
    ]

    alt_messages = [
        {
            "role": "user",
            "content": "Alternative idea: keep the sync SQLAlchemy Session and run the endpoints in a threadpool. Is that sane?",
        },
        {
            "role": "assistant",
            "content": (
                "For a small service it can work if the endpoint is `def` and the session lives "
                "only inside the request. But you lose async I/O benefits and risk blocking the "
                "worker pool under load. For new code I would stay with AsyncSession; if you keep "
                "sync sessions, do not mix them with `async def` endpoints."
            ),
        },
        {
            "role": "user",
            "content": "Understood. Staying async. Thanks.",
        },
    ]

    main = archive(project_id, "demo:fastapi:async-session:001", MAIN_TITLE, main_messages)
    alt = archive(project_id, "demo:fastapi:threadpool:002", ALT_TITLE, alt_messages)
    print("conversation 1:", main["conversation_id"], main["status"], main["message_count"])
    print("conversation 2:", alt["conversation_id"], alt["status"], alt["message_count"])

    fact = upsert(
        project_id,
        "fact",
        "Demo stack: FastAPI 0.115, SQLAlchemy 2.0 async and PostgreSQL 16.",
        importance=7,
    )
    old = upsert(
        project_id,
        "decision",
        "Use a sync SessionLocal inside async FastAPI endpoints.",
        importance=4,
    )
    decision = upsert(
        project_id,
        "decision",
        "Use AsyncSession with async_sessionmaker and await every query in async endpoints.",
        importance=10,
    )
    upsert(
        project_id,
        "constraint",
        "Schema changes go through reviewed Alembic migrations; do not edit the production schema by hand.",
        importance=9,
    )
    upsert(
        project_id,
        "constraint",
        "Load relationships explicitly with selectinload; never touch lazy relationships after the session closes.",
        importance=8,
    )

    status, data = call(
        "POST",
        "/memories/%s/deprecate" % old["id"],
        {"superseded_by": decision["id"]},
    )
    if status != 200:
        raise RuntimeError("cannot deprecate old decision: %s %s" % (status, data))

    print("memories: fact=%s old=%s decision=%s" % (fact["id"], old["id"], decision["id"]))
    print("done: project %s, external ids demo:fastapi:async-session:001 / demo:fastapi:threadpool:002" % project_id)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("seed failed:", error, file=sys.stderr)
        sys.exit(1)
