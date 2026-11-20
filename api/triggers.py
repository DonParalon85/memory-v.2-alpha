"""Trigger phrases: create projects and store memories from plain text.

Rules are line based and bilingual (Russian/English):

    Новый проект: Дом          / New project: Home
    Проект: Дом                / Project: Home
    Запомни: текст             / Remember: text
    Решение: текст             / Decision: text
    Ограничение: текст         / Constraint: text
    Факт: текст                / Fact: text
    Предпочтение: текст        / Preference: text

A "project" line creates the project if it does not exist and routes the
following memory lines to it. Without a project line, memories go to the
project passed by the caller.
"""

import hashlib
import re

PROJECT_RE = re.compile(
    r"(?i)^(?:"
    r"новый\s+проект|new\s+project|проект|project|"
    r"создай\s+проект|создать\s+проект|create\s+project"
    r")\s*[:\-—]\s*(?P<name>.{1,100})$"
)

MEMORY_RULES = [
    ("constraint", re.compile(r"(?i)^(?:ограничение|запрет|нельзя|constraint|forbidden)\s*[:\-—]\s*(?P<content>.{2,2000})$")),
    ("decision", re.compile(r"(?i)^(?:решение|decision)\s*[:\-—]\s*(?P<content>.{2,2000})$")),
    ("preference", re.compile(r"(?i)^(?:предпочтение|preference)\s*[:\-—]\s*(?P<content>.{2,2000})$")),
    ("fact", re.compile(r"(?i)^(?:факт|fact)\s*[:\-—]\s*(?P<content>.{2,2000})$")),
    ("goal", re.compile(r"(?i)^(?:цель|goal)\s*[:\-—]\s*(?P<content>.{2,2000})$")),
    ("config", re.compile(r"(?i)^(?:конфигурация|config)\s*[:\-—]\s*(?P<content>.{2,2000})$")),
    ("fact", re.compile(r"(?i)^(?:запомни|запиши|remember|note)\s*[:\-—]\s*(?P<content>.{2,2000})$")),
]

QUOTES = " \t\"'«»“”„"


def _clean(value):
    return re.sub(r"\s+", " ", value).strip(QUOTES)


def normalize(content):
    return re.sub(r"\s+", " ", content.strip().casefold())


def digest(content):
    return hashlib.sha256(normalize(content).encode("utf-8")).hexdigest()


def parse(text):
    """Return an ordered list of actions without touching the database."""
    actions = []
    current_project = None

    for number, raw in enumerate(str(text or "").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue

        match = PROJECT_RE.match(line)
        if match:
            name = _clean(match.group("name"))
            if name:
                current_project = name
                actions.append(
                    {"action": "project", "name": name, "line": number}
                )
            continue

        for memory_type, pattern in MEMORY_RULES:
            match = pattern.match(line)
            if not match:
                continue
            content = _clean(match.group("content"))
            if content:
                actions.append(
                    {
                        "action": "memory",
                        "type": memory_type,
                        "content": content,
                        "project": current_project,
                        "line": number,
                    }
                )
            break

    return actions


def _find_project(connection, name):
    return connection.execute(
        "SELECT id, name FROM projects WHERE lower(name) = lower(?) LIMIT 1",
        (name,),
    ).fetchone()


def apply(connection, actions, default_project_id=None):
    """Execute parsed actions. Returns a JSON-friendly report."""
    projects = []
    memories = []
    project_ids = {}

    for action in actions:
        if action["action"] == "project":
            name = action["name"]
            row = _find_project(connection, name)
            if row:
                project_ids[name.lower()] = row["id"]
                projects.append({"name": row["name"], "id": row["id"], "created": False})
            else:
                cursor = connection.execute(
                    "INSERT INTO projects (name, description) VALUES (?, ?)",
                    (name, "Создан по триггерной фразе" if re.search(r"[А-Яа-яЁё]", name) else "Created by a trigger phrase"),
                )
                project_ids[name.lower()] = cursor.lastrowid
                projects.append({"name": name, "id": cursor.lastrowid, "created": True})
            continue

        target = None
        if action.get("project"):
            target = project_ids.get(action["project"].lower())
            if target is None:
                row = _find_project(connection, action["project"])
                if row:
                    target = row["id"]
                    project_ids[action["project"].lower()] = target
                else:
                    cursor = connection.execute(
                        "INSERT INTO projects (name, description) VALUES (?, ?)",
                        (action["project"], "Created by a trigger phrase"),
                    )
                    target = cursor.lastrowid
                    project_ids[action["project"].lower()] = target
                    projects.append(
                        {"name": action["project"], "id": target, "created": True}
                    )
        if target is None:
            target = default_project_id

        if target is None:
            memories.append(
                {
                    "content": action["content"],
                    "status": "skipped",
                    "reason": "no project context",
                    "project_id": None,
                }
            )
            continue

        hashed = digest(action["content"])
        existing = connection.execute(
            """
            SELECT id FROM memories
            WHERE project_id = ?
              AND (content = ? OR normalized_hash = ?)
            LIMIT 1
            """,
            (target, action["content"], hashed),
        ).fetchone()

        if existing:
            memories.append(
                {
                    "content": action["content"],
                    "status": "duplicate",
                    "id": existing["id"],
                    "project_id": target,
                }
            )
            continue

        cursor = connection.execute(
            """
            INSERT INTO memories
                (project_id, type, content, source, importance, confidence,
                 status, modality, normalized_hash)
            VALUES (?, ?, ?, 'trigger', 5, 10, 'confirmed', 'assertion', ?)
            """,
            (target, action["type"], action["content"], hashed),
        )
        memories.append(
            {
                "content": action["content"],
                "status": "created",
                "id": cursor.lastrowid,
                "type": action["type"],
                "project_id": target,
            }
        )

    return {"projects": projects, "memories": memories}
