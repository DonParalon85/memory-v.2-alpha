from pathlib import Path
from functools import lru_cache
import hashlib
import hmac
import io
import logging
import os
import platform
import re
import sqlite3
import sys
import time
import zipfile

import pymorphy3

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import (
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
    StreamingResponse,
)
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import settings_store
import triggers
from datetime import datetime

APP_DIR = Path(__file__).resolve().parent
# Native layout: api/app_v2.py -> project root. Docker layout: /app/app_v2.py
# with /app/web and /app/extension next to it.
BASE_DIR = APP_DIR if (APP_DIR / "web").is_dir() else APP_DIR.parent
DB_PATH = Path(os.environ.get("MEMORY_DB", str(BASE_DIR / "memory_v2.db"))).expanduser()
BACKUP_DIR = Path(os.environ.get("MEMORY_BACKUP_DIR", str(DB_PATH.parent / "backups"))).expanduser()


def _ensure_message_schema(connection):
    """Add 2.1 message metadata to an existing database and backfill fingerprints."""
    columns = {row[1] for row in connection.execute("PRAGMA table_info(messages)")}
    additions = {
        "source_fingerprint": "TEXT",
        "revision": "INTEGER NOT NULL DEFAULT 1",
        "updated_at": "TEXT",
        "edited_at": "TEXT",
        "edited_by": "TEXT",
        "manual_override": "INTEGER NOT NULL DEFAULT 0",
        "deleted_at": "TEXT",
        "deleted_by": "TEXT",
    }
    for name, declaration in additions.items():
        if name not in columns:
            connection.execute(
                "ALTER TABLE messages ADD COLUMN %s %s" % (name, declaration)
            )

    connection.execute(
        "UPDATE messages SET updated_at = created_at WHERE updated_at IS NULL"
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS message_revisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            message_id INTEGER NOT NULL,
            revision INTEGER NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            edited_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            edited_by TEXT,
            reason TEXT,
            FOREIGN KEY (message_id)
                REFERENCES messages(id)
                ON DELETE CASCADE
        )
        """
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_messages_revisions_message "
        "ON message_revisions(message_id, revision)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_messages_source_fingerprint "
        "ON messages(conversation_id, source_fingerprint)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_messages_deleted "
        "ON messages(conversation_id, deleted_at)"
    )

    rows = connection.execute(
        """
        SELECT id, role, content
        FROM messages
        WHERE source_fingerprint IS NULL
        """
    ).fetchall()
    for row in rows:
        message_id, role, content = row
        normalized = re.sub(r"\s+", " ", str(content).strip().casefold())
        basis = "{}|{}".format(
            str(role).strip().casefold(),
            normalized,
        )
        fingerprint = hashlib.sha256(basis.encode("utf-8")).hexdigest()
        connection.execute(
            "UPDATE messages SET source_fingerprint = ? WHERE id = ?",
            (fingerprint, message_id),
        )

try:
    _bootstrap = sqlite3.connect(DB_PATH)
    settings_store.ensure_schema(_bootstrap)
    _tables = {
        row[0]
        for row in _bootstrap.execute(
            "select name from sqlite_master where type = 'table'"
        )
    }
    if "memories" in _tables:
        _columns = {row[1] for row in _bootstrap.execute("PRAGMA table_info(memories)")}
        if "title" not in _columns:
            _bootstrap.execute("ALTER TABLE memories ADD COLUMN title TEXT")
        if "url" not in _columns:
            _bootstrap.execute("ALTER TABLE memories ADD COLUMN url TEXT")
    _ensure_message_schema(_bootstrap)
    _bootstrap.commit()
    _bootstrap.close()
except sqlite3.Error:
    pass

app = FastAPI(
    title="Memory API v2",
    version="2.1.0",
)

logger = logging.getLogger("memory.api")
PROCESS_STARTED = time.time()

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^(chrome-extension|moz-extension)://.*$",
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled_exception(request: Request, exc: Exception):
    logger.exception("unhandled error: %s %s", request.method, request.url.path)
    return JSONResponse({"detail": "Internal Server Error"}, status_code=500)

# ---------------------------------------------------------
# Auth
# ---------------------------------------------------------
# If MEMORY_API_TOKEN is set, every route except the ones in
# PUBLIC_PATHS requires `Authorization: Bearer <token>`.
# If it is not set, only loopback clients are served (fail-closed).

API_TOKEN = os.environ.get("MEMORY_API_TOKEN", "").strip()
TRUST_BRIDGE = os.environ.get("MEMORY_TRUST_BRIDGE", "").strip().lower() in {"1", "true", "yes", "on"}

PUBLIC_PATHS = {"/", "/health"}

LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost"}


@app.middleware("http")
async def require_bearer_token(request, call_next):
    if request.url.path in PUBLIC_PATHS:
        return await call_next(request)

    if API_TOKEN:
        expected = "Bearer " + API_TOKEN
        provided = request.headers.get("authorization", "")

        if not hmac.compare_digest(provided, expected):
            return JSONResponse(
                {"detail": "Unauthorized"},
                status_code=401,
            )
    else:
        # Fail closed: without a configured token the API is usable
        # only by local clients (loopback). Binding it to a bridge or
        # LAN address without a token does not expose open routes.
        client = request.client.host if request.client else ""

        if not TRUST_BRIDGE and client not in LOOPBACK_HOSTS:
            return JSONResponse(
                {
                    "detail": (
                        "Unauthorized: MEMORY_API_TOKEN is not configured "
                        "and the client is not local"
                    )
                },
                status_code=401,
            )

    return await call_next(request)


# ---------------------------------------------------------
# Database
# ---------------------------------------------------------

def normalize_memory_content(content: str) -> str:
    """Normalize memory text for deterministic duplicate detection."""
    text = content.strip().casefold()
    text = re.sub(r"\s+", " ", text)
    return text


# ---------------------------------------------------------
# Search normalization (pymorphy3)
# ---------------------------------------------------------
# Russian words are lemmatized. For lemmas longer than five
# letters a short truncated form is indexed as well, so that
# "настроить" and "настройка" share the key "настр".
# English words, numbers and technical tokens are lowercased
# and kept as-is.

SEARCH_TOKEN_RE = re.compile(r"[0-9a-zа-яё]+", re.IGNORECASE)
_CYRILLIC_WORD_RE = re.compile(r"[а-яё]+")
_MORPH = pymorphy3.MorphAnalyzer()


@lru_cache(maxsize=50000)
def search_word_forms(word: str) -> tuple[str, ...]:
    """Return indexed forms for one token (lemma + short stem)."""
    word = word.casefold().replace("ё", "е")

    if not _CYRILLIC_WORD_RE.fullmatch(word):
        # English words, numbers and mixed technical tokens.
        return (word,)

    try:
        lemma = _MORPH.parse(word)[0].normal_form.replace("ё", "е")
    except Exception:
        lemma = word

    forms = [lemma]

    if len(lemma) > 5:
        forms.append(lemma[:5])

    return tuple(dict.fromkeys(forms))


def search_text_tokens(text: str) -> list:
    return SEARCH_TOKEN_RE.findall(
        (text or "").casefold().replace("ё", "е")
    )


def search_normalize_text(text: str) -> str:
    """Normalized text stored in the FTS index."""
    forms = []

    for token in search_text_tokens(text):
        forms.extend(search_word_forms(token))

    return " ".join(forms)


def search_query_groups(query: str) -> list:
    """One OR-group of forms per query token."""
    groups = []

    for token in search_text_tokens(query):
        forms = search_word_forms(token)

        if forms:
            groups.append(forms)

    return groups


def _fts_term(value: str, prefix: bool) -> str:
    quoted = '"' + value.replace('"', '""') + '"'
    return quoted + ("*" if prefix else "")


def build_fts_query(groups: list, mode: str, prefix: bool) -> str:
    parts = []

    for forms in groups:
        terms = [_fts_term(form, prefix) for form in forms]
        parts.append("(" + " OR ".join(terms) + ")")

    if not parts:
        return ""

    joiner = " AND " if mode == "and" else " OR "
    return joiner.join(parts)


# ---------------------------------------------------------
# Epistemic helpers
# ---------------------------------------------------------
# A statement is not automatically a fact. Only explicit,
# non-hedged statements made by the user may become facts.
# Everything else is either a proposal or is not stored at all.

HEDGE_PATTERN = re.compile(
    r"(?i)(?:\bвозможно\b|\bнаверное\b|\bкажется\b|\bдумаю\b|\bдумается\b|"
    r"\bпредполож\w*|\bпредполагаю\b|\bможет быть\b|\bвроде\b|"
    r"\bскорее всего\b|\bвероятно\b|\bпохоже\b|\bнадо бы\b|"
    r"\bстоит попробовать\b|\bне исключено\b|\bя бы\b|\bесли бы\b|"
    r"\bмне кажется\b|\bвроде бы\b|\bне уверен\b)"
)

STOPWORDS = {
    "еще", "ещё", "уже", "только", "очень", "также", "более", "менее",
    "чтобы", "потому", "поэтому", "когда", "если", "через", "между",
    "можно", "надо", "нужно", "будет", "было", "были", "есть", "быть",
    "этот", "эта", "эти", "того", "тому", "который", "которая", "которые",
    "свой", "своя", "свои", "себя", "меня", "тебя", "него", "нее",
    "всего", "всех", "всем", "лишь", "даже", "пусть", "весь", "вся",
    "мое", "моя", "мои", "мой", "тебе", "вам", "вас",
}


def content_tokens(value: str) -> set:
    """Tokens used for overlap detection (not for storage)."""
    text = normalize_memory_content(value).replace("ё", "е")
    words = re.findall(r"[а-яёa-z0-9]+", text)
    return {w for w in words if len(w) > 2 and w not in STOPWORDS}


def memory_similarity(left: str, right: str) -> float:
    """Jaccard overlap of meaningful tokens, 0.0 .. 1.0."""
    a = content_tokens(left)
    b = content_tokens(right)

    if not a or not b:
        return 0.0

    return len(a & b) / len(a | b)


SIMILARITY_THRESHOLD = 0.6


def constraint_is_partial_duplicate(
    existing: str,
    candidate: str,
) -> bool:
    """
    Detect a constraint candidate that is a meaningful contiguous
    part of an existing constraint.

    Token-set inclusion alone is too permissive:
    "Не выполнять изменения." could incorrectly match a larger
    constraint containing the words "не", "выполнять", "изменения".

    We therefore require a contiguous phrase of at least 3 tokens.
    """
    existing_norm = normalize_memory_content(existing)
    candidate_norm = normalize_memory_content(candidate)

    existing_tokens = re.findall(
        r"[а-яёa-z0-9-]+",
        existing_norm,
    )
    candidate_tokens = re.findall(
        r"[а-яёa-z0-9-]+",
        candidate_norm,
    )

    if len(candidate_tokens) < 3:
        return False

    candidate_len = len(candidate_tokens)

    for start in range(
        len(existing_tokens) - candidate_len + 1
    ):
        if (
            existing_tokens[start:start + candidate_len]
            == candidate_tokens
        ):
            return True

    return False


def connect_db(path=None):
    db = sqlite3.connect(path or DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    # Triggers call memory_norm() to keep FTS indexes in sync.
    db.create_function(
        "memory_norm",
        1,
        search_normalize_text,
        deterministic=True,
    )
    return db


def get_db():
    return connect_db()


# ---------------------------------------------------------
# Models
# ---------------------------------------------------------

class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = None


class MemoryCreate(BaseModel):
    project_id: int | None = None
    type: str = Field(min_length=1, max_length=30)
    content: str = Field(min_length=1)
    source: str | None = Field(default=None, max_length=100)
    importance: int = Field(default=5, ge=1, le=10)
    confidence: int = Field(default=10, ge=1, le=10)
    expires_at: str | None = None


class ConversationCreate(BaseModel):
    project_id: int | None = None
    title: str = Field(min_length=1, max_length=200)
    source: str | None = Field(default=None, max_length=100)


class MessageCreate(BaseModel):
    role: str = Field(min_length=1, max_length=30)
    content: str = Field(min_length=1)


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = None
    status: str | None = Field(default=None, max_length=30)


class ConversationUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    source: str | None = Field(default=None, max_length=100)
    ended_at: str | None = None


class MessageUpdate(BaseModel):
    role: str | None = Field(default=None, min_length=1, max_length=30)
    content: str | None = Field(default=None, min_length=1)
    edited_by: str | None = Field(default=None, max_length=100)
    reason: str | None = Field(default=None, max_length=500)
    expected_updated_at: str | None = None
    expected_revision: int | None = Field(default=None, ge=1)


class ConversationArchiveCreate(BaseModel):
    project_id: int | None = None
    title: str = Field(min_length=1, max_length=200)
    source: str | None = Field(default=None, max_length=100)
    external_id: str | None = Field(default=None, max_length=200)
    messages: list[MessageCreate] = Field(min_length=1)


# ---------------------------------------------------------
# Basic
# ---------------------------------------------------------

@app.get("/")
def root():
    return {
        "status": "ok",
        "service": "memory-api",
        "version": "2.1.0",
        "ui": "/ui/",
    }


@app.get("/health")
def health():
    try:
        with get_db() as db:
            db.execute("SELECT 1").fetchone()

        return {
            "status": "healthy",
            "database": "ok",
            "database_file": str(DB_PATH),
            "auth": "bearer" if API_TOKEN else "none",
        }

    except sqlite3.Error as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        )


# ---------------------------------------------------------
# Projects
# ---------------------------------------------------------

@app.get("/projects")
def list_projects():
    with get_db() as db:
        rows = db.execute(
            """
            SELECT id, name, description, status,
                   created_at, updated_at
            FROM projects
            ORDER BY id
            """
        ).fetchall()

    return {
        "count": len(rows),
        "projects": [dict(row) for row in rows],
    }


@app.get("/projects/{project_id}")
def get_project(project_id: int):
    with get_db() as db:
        row = db.execute(
            """
            SELECT id, name, description, status,
                   created_at, updated_at
            FROM projects
            WHERE id = ?
            """,
            (project_id,),
        ).fetchone()

    if row is None:
        raise HTTPException(
            status_code=404,
            detail="Project not found",
        )

    return dict(row)


@app.post("/projects")
def create_project(project: ProjectCreate):
    with get_db() as db:
        try:
            cursor = db.execute(
                """
                INSERT INTO projects
                    (name, description)
                VALUES (?, ?)
                """,
                (
                    project.name,
                    project.description,
                ),
            )
            db.commit()

        except sqlite3.IntegrityError:
            raise HTTPException(
                status_code=409,
                detail="Project already exists",
            )

        row = db.execute(
            """
            SELECT id, name, description, status,
                   created_at, updated_at
            FROM projects
            WHERE id = ?
            """,
            (cursor.lastrowid,),
        ).fetchone()

    return dict(row)


# ---------------------------------------------------------
# Memories
# ---------------------------------------------------------


@app.post("/memories/upsert")
def upsert_memory(data: MemoryCreate):
    normalized_hash = hashlib.sha256(
        normalize_memory_content(data.content).encode("utf-8")
    ).hexdigest()

    with get_db() as db:
        project = db.execute(
            "SELECT id FROM projects WHERE id = ?",
            (data.project_id,),
        ).fetchone()

        if project is None:
            raise HTTPException(
                status_code=404,
                detail="Project not found",
            )

        existing = db.execute(
            """
            SELECT *
            FROM memories
            WHERE project_id = ?
              AND (
                    normalized_hash = ?
                 OR (
                        normalized_hash IS NULL
                    AND type = ?
                    AND content = ?
                    )
              )
            LIMIT 1
            """,
            (
                data.project_id,
                normalized_hash,
                data.type,
                data.content,
            ),
        ).fetchone()

        if existing is not None:
            # Backfill the hash for legacy rows found by exact text.
            db.execute(
                """
                UPDATE memories
                SET normalized_hash = ?
                WHERE id = ?
                  AND normalized_hash IS NULL
                """,
                (normalized_hash, existing["id"]),
            )
            db.commit()

            row = db.execute(
                """
                SELECT *
            FROM memories
                WHERE id = ?
                """,
                (existing["id"],),
            ).fetchone()

            return {
                "created": False,
                "duplicate": True,
                "memory": dict(row),
            }

        cursor = db.execute(
            """
            INSERT INTO memories
            (
                project_id,
                type,
                content,
                source,
                importance,
                confidence,
                expires_at,
                status,
                modality,
                normalized_hash
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'confirmed', 'assertion', ?)
            """,
            (
                data.project_id,
                data.type,
                data.content,
                data.source,
                data.importance,
                data.confidence,
                data.expires_at,
                normalized_hash,
            ),
        )

        db.commit()

        row = db.execute(
            """
            SELECT *
            FROM memories
            WHERE id = ?
            """,
            (cursor.lastrowid,),
        ).fetchone()

    return {
        "created": True,
        "duplicate": False,
        "memory": dict(row),
    }


@app.post("/memories")
def create_memory(memory: MemoryCreate):
    normalized_hash = hashlib.sha256(
        normalize_memory_content(memory.content).encode("utf-8")
    ).hexdigest()

    with get_db() as db:

        if memory.project_id is not None:
            project = db.execute(
                "SELECT id FROM projects WHERE id = ?",
                (memory.project_id,),
            ).fetchone()

            if project is None:
                raise HTTPException(
                    status_code=404,
                    detail="Project not found",
                )

        existing = db.execute(
            """
            SELECT *
            FROM memories
            WHERE project_id IS ?
              AND normalized_hash = ?
            LIMIT 1
            """,
            (memory.project_id, normalized_hash),
        ).fetchone()

        if existing is not None:
            row = db.execute(
                """
                SELECT *
            FROM memories
                WHERE id = ?
                """,
                (existing["id"],),
            ).fetchone()

            return {
                **dict(row),
                "duplicate": True,
            }

        cursor = db.execute(
            """
            INSERT INTO memories
                (
                    project_id,
                    type,
                    content,
                    source,
                    importance,
                    confidence,
                    expires_at,
                    status,
                    modality,
                    normalized_hash
                )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'confirmed', 'assertion', ?)
            """,
            (
                memory.project_id,
                memory.type,
                memory.content,
                memory.source,
                memory.importance,
                memory.confidence,
                memory.expires_at,
                normalized_hash,
            ),
        )

        db.commit()

        row = db.execute(
            """
            SELECT *
            FROM memories
            WHERE id = ?
            """,
            (cursor.lastrowid,),
        ).fetchone()

    return {
        **dict(row),
        "duplicate": False,
    }


BM25_WEIGHT = 1.0
IMPORTANCE_WEIGHT = 0.10
CONFIDENCE_WEIGHT = 0.05


def _memory_search_rows(
    db,
    fts_query: str,
    project_id: int | None,
    status: str | None,
    limit: int,
    exclude_ids: list,
):
    sql = """
        SELECT
            m.*,
            bm25(memories_fts_norm) AS bm25_rank
        FROM memories_fts_norm
        JOIN memories m ON m.id = memories_fts_norm.rowid
        WHERE memories_fts_norm MATCH ?
    """

    params = [fts_query]

    if project_id is not None:
        sql += " AND m.project_id = ?"
        params.append(project_id)

    if status and status != "any":
        sql += " AND m.status = ?"
        params.append(status)

    if exclude_ids:
        placeholders = ",".join("?" for _ in exclude_ids)
        sql += f" AND m.id NOT IN ({placeholders})"
        params.extend(exclude_ids)

    sql += """
        ORDER BY (
            -bm25(memories_fts_norm) * ?
            + m.importance * ?
            + m.confidence * ?
        ) DESC, m.id DESC
        LIMIT ?
    """

    params.extend([
        BM25_WEIGHT,
        IMPORTANCE_WEIGHT,
        CONFIDENCE_WEIGHT,
        limit,
    ])

    return db.execute(sql, params).fetchall()


def _message_search_rows(
    db,
    fts_query: str,
    project_id: int | None,
    limit: int,
    exclude_ids: list,
    conversation_id: int | None = None,
):
    sql = """
        SELECT
            msg.id,
            msg.conversation_id,
            msg.role,
            msg.content,
            msg.created_at,
            c.title AS conversation_title,
            c.project_id,
            bm25(messages_fts) AS bm25_rank
        FROM messages_fts
        JOIN messages msg ON msg.id = messages_fts.rowid
        JOIN conversations c ON c.id = msg.conversation_id
        WHERE messages_fts MATCH ?
          AND msg.deleted_at IS NULL
    """

    params = [fts_query]

    if project_id is not None:
        sql += " AND c.project_id = ?"
        params.append(project_id)

    if conversation_id is not None:
        sql += " AND msg.conversation_id = ?"
        params.append(conversation_id)

    if exclude_ids:
        placeholders = ",".join("?" for _ in exclude_ids)
        sql += f" AND msg.id NOT IN ({placeholders})"
        params.extend(exclude_ids)

    sql += """
        ORDER BY (-bm25(messages_fts) * ?) DESC, msg.id DESC
        LIMIT ?
    """

    params.extend([BM25_WEIGHT, limit])

    return db.execute(sql, params).fetchall()


@app.get("/memories/search")
def search_memories(
    q: str = Query(min_length=1),
    project_id: int | None = None,
    conversation_id: int | None = None,
    status: str | None = Query(default="confirmed"),
    limit: int = Query(default=20, ge=1, le=100),
    include_messages: bool = False,
):
    groups = search_query_groups(q)

    if not groups:
        return {
            "query": q,
            "fts_query": "",
            "search_mode": "none",
            "count": 0,
            "memories": [],
            "messages_count": 0,
            "messages": [],
        }

    strict_query = build_fts_query(groups, "and", prefix=False)
    soft_query = build_fts_query(groups, "or", prefix=True)

    memories = []
    messages = []
    memory_ids = []
    message_ids = []
    mode = "strict"

    try:
        with get_db() as db:
            for row in _memory_search_rows(
                db,
                strict_query,
                project_id,
                status,
                limit,
                [],
            ):
                item = dict(row)
                item["relevance"] = round(
                    -item["bm25_rank"] * BM25_WEIGHT
                    + item["importance"] * IMPORTANCE_WEIGHT
                    + item["confidence"] * CONFIDENCE_WEIGHT,
                    6,
                )
                memories.append(item)
                memory_ids.append(item["id"])

            # Soft pass: OR + prefixes, only if the strict pass
            # did not fill the requested limit.
            if len(memories) < limit and soft_query != strict_query:
                mode = "strict+soft"

                for row in _memory_search_rows(
                    db,
                    soft_query,
                    project_id,
                    status,
                    limit - len(memories),
                    memory_ids,
                ):
                    item = dict(row)
                    item["relevance"] = round(
                        -item["bm25_rank"] * BM25_WEIGHT
                        + item["importance"] * IMPORTANCE_WEIGHT
                        + item["confidence"] * CONFIDENCE_WEIGHT,
                        6,
                    )
                    memories.append(item)
                    memory_ids.append(item["id"])

            if include_messages:
                for row in _message_search_rows(
                    db,
                    strict_query,
                    project_id,
                    limit,
                    [],
                    conversation_id,
                ):
                    item = dict(row)
                    item["relevance"] = round(
                        -item["bm25_rank"] * BM25_WEIGHT,
                        6,
                    )
                    messages.append(item)
                    message_ids.append(item["id"])

                if len(messages) < limit and soft_query != strict_query:
                    for row in _message_search_rows(
                        db,
                        soft_query,
                        project_id,
                        limit - len(messages),
                        message_ids,
                        conversation_id,
                    ):
                        item = dict(row)
                        item["relevance"] = round(
                            -item["bm25_rank"] * BM25_WEIGHT,
                            6,
                        )
                        messages.append(item)
                        message_ids.append(item["id"])

    except sqlite3.OperationalError as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Search error: {exc}",
        )

    return {
        "query": q,
        "fts_query": strict_query,
        "search_mode": mode,
        "count": len(memories),
        "memories": memories,
        "messages_count": len(messages),
        "messages": messages,
    }



# ---------------------------------------------------------
# Conversation memory extraction — preview only
# ---------------------------------------------------------

@app.get("/conversations/{conversation_id}/extract")
def extract_conversation_memory(conversation_id: int):
    """
    Preview-only memory extraction.

    Ничего не записывает в memories.
    Для каждого кандидата возвращает action и reason.
    """

    with get_db() as db:
        conversation = db.execute(
            """
            SELECT id, project_id, title, source
            FROM conversations
            WHERE id = ?
            """,
            (conversation_id,),
        ).fetchone()

        if conversation is None:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found",
            )

        messages = db.execute(
            """
            SELECT id, role, content, created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY id
            """,
            (conversation_id,),
        ).fetchall()

        existing = db.execute(
            """
            SELECT *
            FROM memories
            WHERE project_id = ?
            ORDER BY id
            """,
            (conversation["project_id"],),
        ).fetchall()

    candidates = []

    roles = {message["id"]: message["role"] for message in messages}
    texts = {message["id"]: message["content"] for message in messages}

    def add_candidate(
        message_id,
        memory_type,
        content,
        importance,
        confidence=7,
        action="create",
        reason=None,
    ):
        content = " ".join(content.split()).strip()

        if not content:
            return

        role = roles.get(message_id)
        # Hedge markers may live outside the extracted fragment, so
        # the whole source message is inspected as well.
        hedged = bool(
            HEDGE_PATTERN.search(content)
            or HEDGE_PATTERN.search(texts.get(message_id, ""))
        )

        if role == "assistant":
            # The assistant's own words are never facts.
            modality = "hypothesis"
            status = "proposed"
            action = "skip"
            reason = "assistant statement is not a fact"
            confidence = min(confidence, 3)
        elif hedged:
            # A hedged user statement may be kept only as a proposal.
            modality = "hypothesis"
            status = "proposed"
            confidence = min(confidence, 3)

            if action == "create":
                reason = "hedged statement: stored as proposal, not fact"
        else:
            modality = "assertion"
            status = "confirmed"

        candidates.append(
            {
                "message_id": message_id,
                "type": memory_type,
                "content": content,
                "source": f"conversation:{conversation_id}",
                "importance": importance,
                "confidence": confidence,
                "modality": modality,
                "status": status,
                "source_role": role,
                "quote": content[:500],
                "similarity": None,
                "action": action,
                "reason": reason,
                "existing_memory_id": None,
                "duplicate": False,
            }
        )

    for message in messages:
        content = message["content"].strip()

        if message["role"] not in ("user", "assistant"):
            continue

        # ---------------------------------------------
        # GOAL
        # ---------------------------------------------
        if "Цель:" in content:
            part = content.split("Цель:", 1)[1]

            if "Главный принцип" in part:
                part = part.split("Главный принцип", 1)[0]

            add_candidate(
                message["id"],
                "goal",
                part,
                10,
                9,
            )

        # ---------------------------------------------
        # CONSTRAINT
        # ---------------------------------------------
        if "Главный принцип работы:" in content:
            part = content.split(
                "Главный принцип работы:", 1
            )[1]

            add_candidate(
                message["id"],
                "constraint",
                part,
                10,
                9,
            )

        # ---------------------------------------------
        # ARCHITECTURE DECISIONS
        # ---------------------------------------------
        if "Выбрана поэтапная архитектура" in content:
            add_candidate(
                message["id"],
                "decision",
                "На текущем этапе использовать SQLite + FTS5 как лёгкое локальное хранилище памяти.",
                9,
                9,
            )

            if "Тяжёлые компоненты" in content:
                add_candidate(
                    message["id"],
                    "decision",
                    "Тяжёлые компоненты и семантический поиск пока не устанавливать.",
                    8,
                    8,
                )

        # ---------------------------------------------
        # PROJECT SEPARATION
        # ---------------------------------------------
        if "Память должна быть разделена по проектам" in content:
            add_candidate(
                message["id"],
                "decision",
                "Долговременная память разделяется по проектам и не должна превращаться в архив всего подряд.",
                10,
                10,
            )

        # ---------------------------------------------
        # STORAGE ARCHITECTURE
        # ---------------------------------------------
        if (
            "memories используются для долговременной информации"
            in content
        ):
            add_candidate(
                message["id"],
                "decision",
                "memories используются для долговременной информации, а conversations/messages — как архивный слой разговоров.",
                9,
                10,
            )

    # ---------------------------------------------
    # GENERAL EXTRACTION RULES
    # ---------------------------------------------
    # Conservative extraction for ordinary conversations.
    #
    # Only explicit, declarative statements are accepted.
    # Current discussion context is intentionally not stored
    # unless it represents a stable preference or decision.

    for message in messages:
        content = message["content"].strip()

        if message["role"] not in ("user", "assistant"):
            continue

        # GOAL:
        # Explicit declarative forms:
        # "Цель — ..."
        # "Цель: ..."
        #
        # The dedicated "Цель:" rule above already handles the
        # colon form. Therefore the generic rule handles only
        # dash forms to avoid producing the same candidate twice.
        match = re.search(
            r"(?i)\bцель\s*[—-]\s*([^.;\n]{10,300})",
            content,
        )
        if match:
            statement = match.group(1).strip()
            add_candidate(
                message["id"],
                "goal",
                statement,
                8,
                8,
            )

        # CONSTRAINT:
        # Explicit negative restrictions:
        # "нельзя ..."
        # "не ..."
        #
        # "не ..." is intentionally limited to a short declarative
        # restriction and stops at punctuation/comma, just like
        # the "нельзя ..." rule. This avoids treating arbitrary
        # negative sentences as constraints.
        match = re.search(
            r"(?i)\bнельзя\s+([^.;,\n]{10,300})",
            content,
        )
        if match:
            statement = match.group(1).strip()
            add_candidate(
                message["id"],
                "constraint",
                f"Не {statement}.",
                9,
                8,
            )
        else:
            # Leading "Не ..." is treated as a constraint only when
            # "не" is followed by an infinitive:
            # "Не менять ...", "Не удалять ...",
            # "Не устанавливать ...", "Не запускать ...".
            #
            # This intentionally rejects ordinary negative statements:
            # "Не уверен ...", "Не думаю ...", "Не считаю ...",
            # "Не хочу ...", "Не нужно ...", "Не должна ...".
            #
            # Russian infinitives normally end in -ть, -ти or -чь.
            match = re.search(
                r"(?i)^\s*не\s+"
                r"((?:[а-яё-]+(?:ть|ти|чь))\s+[^.;,\n]{5,300})",
                content,
            )
            if match:
                statement = match.group(1).strip()
                add_candidate(
                    message["id"],
                    "constraint",
                    f"Не {statement}.",
                    9,
                    8,
                )

        # FACT:
        # "Основная база — SQLite,
        #  рассматривается переход на PostgreSQL."
        #
        # Capture only the declared value before the following
        # comma, so temporary comparison context is not included.
        match = re.search(
            r"(?i)\b(основная|основной|основное|текущая|текущий|текущее)"
            r"\s+([^—\-\n,.;]{2,80}?)\s*[—-]\s*([^,.;\n]{2,160})",
            content,
        )
        if match:
            subject = match.group(2).strip()
            value = match.group(3).strip()

            add_candidate(
                message["id"],
                "fact",
                f"{subject} — {value}.",
                8,
                8,
            )

        # CONFIG:
        # "Сервер — app-01 (8 vCPU, 16 GB RAM)."
        #
        # This rule is deliberately limited to explicit equipment
        # configuration labels. It must not classify arbitrary
        # "система" or "акустика" mentions as configuration.
        match = re.search(
            r"(?i)\b(усилительная часть|усилитель|источник|цап|dac|процессор|сервер)"
            r"\s*[—-]\s*([^.;\n]{2,160})",
            content,
        )
        if match:
            subject = match.group(1).strip()
            value = match.group(2).strip()

            add_candidate(
                message["id"],
                "config",
                f"{subject} — {value}.",
                8,
                8,
            )

        # PREFERENCE:
        # "Важно оценивать акустику ... и сначала проводить ..."
        match = re.search(
            r"(?i)\bважно\s+([^.;\n]{10,300})",
            content,
        )
        if match:
            statement = match.group(1).strip()

            add_candidate(
                message["id"],
                "preference",
                f"Важно {statement}.",
                7,
                7,
            )

        # PREFERENCE:
        # "Предпочитаю сначала ..."
        match = re.search(
            r"(?i)\bпредпочита(?:ю|ем|ет)\s+([^.;\n]{10,240})",
            content,
        )
        if match:
            statement = match.group(1).strip()

            add_candidate(
                message["id"],
                "preference",
                f"Предпочтение: {statement}.",
                7,
                7,
            )

        # DECISION:
        # "Выбрано ...", "Решено ...", "Решил ..."
        match = re.search(
            r"(?i)\b(выбрано|выбрали|решено|решил|решили)\s+([^.;\n]{10,240})",
            content,
        )
        if match:
            statement = match.group(2).strip()

            add_candidate(
                message["id"],
                "decision",
                statement,
                8,
                7,
            )

    # ---------------------------------------------
    # DUPLICATE CHECK
    # ---------------------------------------------
    for candidate in candidates:
        if candidate["action"] == "skip":
            continue

        normalized_candidate = normalize_memory_content(
            candidate["content"]
        )

        for memory in existing:
            normalized_existing = normalize_memory_content(
                memory["content"]
            )

            exact_duplicate = (
                candidate["type"] == memory["type"]
                and normalized_candidate == normalized_existing
            )

            partial_constraint_duplicate = (
                candidate["type"] == "constraint"
                and memory["type"] == "constraint"
                and constraint_is_partial_duplicate(
                    memory["content"],
                    candidate["content"],
                )
            )

            if exact_duplicate or partial_constraint_duplicate:
                candidate["existing_memory_id"] = memory["id"]
                candidate["duplicate"] = True
                candidate["action"] = "skip"
                candidate["reason"] = (
                    "identical memory already exists"
                    if exact_duplicate
                    else "constraint is already contained in existing memory"
                )
                break

    # ---------------------------------------------
    # SIMILARITY CHECK
    # ---------------------------------------------
    # Overlapping but differently worded statements are not
    # created silently: they are surfaced as merge suggestions.
    for candidate in candidates:
        if candidate["action"] != "create":
            continue

        best_memory = None
        best_score = 0.0

        for memory in existing:
            if memory["type"] != candidate["type"]:
                continue

            score = memory_similarity(
                candidate["content"],
                memory["content"],
            )

            if score > best_score:
                best_score = score
                best_memory = memory

        if best_memory is not None and best_score >= SIMILARITY_THRESHOLD:
            candidate["action"] = "merge_suggested"
            candidate["existing_memory_id"] = best_memory["id"]
            candidate["similarity"] = round(best_score, 3)
            candidate["reason"] = (
                "similar memory exists: review before creating"
            )

    # ---------------------------------------------
    # FINAL DECISION SUMMARY
    # ---------------------------------------------
    create_count = sum(
        1 for c in candidates if c["action"] == "create"
    )

    skip_count = sum(
        1 for c in candidates if c["action"] == "skip"
    )

    merge_count = sum(
        1 for c in candidates if c["action"] == "merge_suggested"
    )

    return {
        "conversation_id": conversation_id,
        "project_id": conversation["project_id"],
        "title": conversation["title"],
        "message_count": len(messages),
        "candidate_count": len(candidates),
        "create_count": create_count,
        "skip_count": skip_count,
        "merge_count": merge_count,
        "write_mode": False,
        "candidates": candidates,
    }



@app.post("/conversations/{conversation_id}/extract/apply")
def apply_extracted_memory(conversation_id: int):
    """
    Apply only approved `create` candidates produced by extract.

    The operation is idempotent:
    duplicate memories are not created.
    """

    # Получаем текущий preview.
    preview = extract_conversation_memory(conversation_id)

    created = []
    skipped = []

    with get_db() as db:
        for candidate in preview["candidates"]:

            if candidate["action"] != "create":
                skipped.append({
                    "content": candidate["content"],
                    "reason": candidate["reason"],
                    "existing_memory_id": candidate["existing_memory_id"],
                })
                continue

            # Точная защита от дублей прямо перед INSERT.
            normalized = normalize_memory_content(
                candidate["content"]
            )
            normalized_hash = hashlib.sha256(
                normalized.encode("utf-8")
            ).hexdigest()

            existing = db.execute(
                """
                SELECT *
            FROM memories
                WHERE project_id = ?
                  AND (
                        content = ?
                     OR normalized_hash = ?
                  )
                LIMIT 1
                """,
                (
                    preview["project_id"],
                    candidate["content"],
                    normalized_hash,
                ),
            ).fetchone()

            if existing:
                skipped.append({
                    "content": candidate["content"],
                    "reason": "duplicate detected during apply",
                    "existing_memory_id": existing["id"],
                })
                continue

            cursor = db.execute(
                """
                INSERT INTO memories (
                    project_id,
                    type,
                    content,
                    source,
                    importance,
                    confidence,
                    status,
                    modality,
                    source_message_id,
                    source_role,
                    quote,
                    normalized_hash
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    preview["project_id"],
                    candidate["type"],
                    candidate["content"],
                    candidate["source"],
                    candidate["importance"],
                    candidate["confidence"],
                    candidate.get("status", "confirmed"),
                    candidate.get("modality", "assertion"),
                    candidate.get("message_id"),
                    candidate.get("source_role"),
                    candidate.get("quote"),
                    normalized_hash,
                ),
            )

            memory_id = cursor.lastrowid

            created.append({
                "id": memory_id,
                "type": candidate["type"],
                "content": candidate["content"],
                "importance": candidate["importance"],
                "confidence": candidate["confidence"],
                "status": candidate.get("status", "confirmed"),
                "modality": candidate.get("modality", "assertion"),
            })

        db.commit()

    return {
        "conversation_id": conversation_id,
        "project_id": preview["project_id"],
        "created_count": len(created),
        "skipped_count": len(skipped),
        "created": created,
        "skipped": skipped,
    }


# ---------------------------------------------------------
# Conversation archive
# ---------------------------------------------------------


@app.get("/memories/{memory_id}")
def get_memory(memory_id: int):
    with get_db() as db:
        row = db.execute(
            """
            SELECT *
            FROM memories
            WHERE id = ?
            """,
            (memory_id,),
        ).fetchone()

    if row is None:
        raise HTTPException(
            status_code=404,
            detail="Memory not found",
        )

    return dict(row)


class MemoryUpdate(BaseModel):
    project_id: int | None = None
    type: str | None = Field(default=None, min_length=1, max_length=30)
    content: str | None = Field(default=None, min_length=1)
    title: str | None = Field(default=None, max_length=300)
    url: str | None = Field(default=None, max_length=2000)
    source: str | None = Field(default=None, max_length=100)
    importance: int | None = Field(default=None, ge=1, le=10)
    confidence: int | None = Field(default=None, ge=1, le=10)
    expires_at: str | None = None


@app.put("/memories/{memory_id}")
def update_memory(memory_id: int, memory: MemoryUpdate):
    with get_db() as db:
        existing = db.execute(
            """
            SELECT *
            FROM memories
            WHERE id = ?
            """,
            (memory_id,),
        ).fetchone()

        if existing is None:
            raise HTTPException(
                status_code=404,
                detail="Memory not found",
            )

        if memory.project_id is not None:
            project = db.execute(
                "SELECT id FROM projects WHERE id = ?",
                (memory.project_id,),
            ).fetchone()

            if project is None:
                raise HTTPException(
                    status_code=404,
                    detail="Project not found",
                )

        target_project = (
            memory.project_id
            if memory.project_id is not None
            else existing["project_id"]
        )

        new_hash = None
        if memory.content is not None:
            new_hash = hashlib.sha256(
                normalize_memory_content(memory.content).encode("utf-8")
            ).hexdigest()
        elif memory.project_id is not None:
            new_hash = existing["normalized_hash"]

        if new_hash is not None:
            conflict = db.execute(
                """
                SELECT *
            FROM memories
                WHERE project_id IS ?
                  AND normalized_hash = ?
                  AND id <> ?
                LIMIT 1
                """,
                (target_project, new_hash, memory_id),
            ).fetchone()

            if conflict is not None:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        "Another memory in this project has the same "
                        f"content (id={conflict['id']})"
                    ),
                )

        fields = []
        values = []

        for field in (
            "project_id",
            "type",
            "content",
            "title",
            "url",
            "source",
            "importance",
            "confidence",
            "expires_at",
        ):
            value = getattr(memory, field)

            if value is not None:
                fields.append(f"{field} = ?")
                values.append(value)

        if new_hash is not None:
            fields.append("normalized_hash = ?")
            values.append(new_hash)

        if not fields:
            raise HTTPException(
                status_code=400,
                detail="No fields to update",
            )

        fields.append("updated_at = CURRENT_TIMESTAMP")
        values.append(memory_id)

        db.execute(
            f"""
            UPDATE memories
            SET {", ".join(fields)}
            WHERE id = ?
            """,
            values,
        )

        db.commit()

        row = db.execute(
            """
            SELECT *
            FROM memories
            WHERE id = ?
            """,
            (memory_id,),
        ).fetchone()

    return dict(row)


@app.delete("/memories/{memory_id}")
def delete_memory(memory_id: int):
    with get_db() as db:
        existing = db.execute(
            "SELECT id FROM memories WHERE id = ?",
            (memory_id,),
        ).fetchone()

        if existing is None:
            raise HTTPException(
                status_code=404,
                detail="Memory not found",
            )

        db.execute(
            "DELETE FROM memories WHERE id = ?",
            (memory_id,),
        )

        db.commit()

    return {
        "status": "deleted",
        "id": memory_id,
    }



@app.get("/memories")
def list_memories(
    project_id: int | None = None,
    type: str | None = None,
    status: str | None = Query(default="confirmed"),
    limit: int = Query(default=20, ge=1, le=100),
):
    query = """
        SELECT *
            FROM memories
        WHERE 1=1
    """

    params = []

    if project_id is not None:
        query += " AND project_id = ?"
        params.append(project_id)

    if type is not None:
        query += " AND type = ?"
        params.append(type)

    if status and status != "any":
        query += " AND status = ?"
        params.append(status)

    query += """
        ORDER BY importance DESC, id DESC
        LIMIT ?
    """

    params.append(limit)

    with get_db() as db:
        rows = db.execute(query, params).fetchall()

    return {
        "count": len(rows),
        "memories": [dict(row) for row in rows],
    }



@app.post("/memories/{memory_id}/confirm")
def confirm_memory(memory_id: int):
    """Turn a proposal into a confirmed fact."""
    with get_db() as db:
        row = db.execute(
            "SELECT id FROM memories WHERE id = ?",
            (memory_id,),
        ).fetchone()

        if row is None:
            raise HTTPException(
                status_code=404,
                detail="Memory not found",
            )

        db.execute(
            """
            UPDATE memories
            SET status = 'confirmed',
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (memory_id,),
        )
        db.commit()

        updated = db.execute(
            """
            SELECT *
            FROM memories
            WHERE id = ?
            """,
            (memory_id,),
        ).fetchone()

    return {"memory": dict(updated)}


class MemoryDeprecate(BaseModel):
    superseded_by: int | None = None


@app.post("/memories/{memory_id}/deprecate")
def deprecate_memory(
    memory_id: int,
    payload: MemoryDeprecate | None = None,
):
    """Retire a memory without deleting history."""
    with get_db() as db:
        row = db.execute(
            "SELECT id FROM memories WHERE id = ?",
            (memory_id,),
        ).fetchone()

        if row is None:
            raise HTTPException(
                status_code=404,
                detail="Memory not found",
            )

        db.execute(
            """
            UPDATE memories
            SET status = 'deprecated',
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (memory_id,),
        )

        if payload is not None and payload.superseded_by:
            # The replacement memory records what it supersedes.
            db.execute(
                """
                UPDATE memories
                SET supersedes_id = ?
                WHERE id = ?
                """,
                (memory_id, payload.superseded_by),
            )

        db.commit()

        updated = db.execute(
            """
            SELECT *
            FROM memories
            WHERE id = ?
            """,
            (memory_id,),
        ).fetchone()

        replacement = None
        if payload is not None and payload.superseded_by:
            replacement = db.execute(
                """
                SELECT *
            FROM memories
                WHERE id = ?
                """,
                (payload.superseded_by,),
            ).fetchone()

    return {
        "memory": dict(updated),
        "replacement": dict(replacement) if replacement else None,
    }


@app.get("/audit/summary")
def audit_summary():
    """Inventory of memory states for manual review."""
    with get_db() as db:
        by_status = [
            dict(row)
            for row in db.execute(
                """
                SELECT *
            FROM memories
                GROUP BY status
                ORDER BY status
                """
            )
        ]

        by_modality = [
            dict(row)
            for row in db.execute(
                """
                SELECT *
            FROM memories
                GROUP BY modality
                ORDER BY modality
                """
            )
        ]

        proposed = [
            dict(row)
            for row in db.execute(
                """
                SELECT *
            FROM memories
                WHERE status = 'proposed'
                ORDER BY id DESC
                """
            )
        ]

        trace_missing = db.execute(
            """
            SELECT *
            FROM memories
            WHERE source_message_id IS NULL
              AND source LIKE 'conversation:%'
            """
        ).fetchone()[0]

        duplicate_groups = [
            dict(row)
            for row in db.execute(
                """
                SELECT *
            FROM memories
                WHERE normalized_hash IS NOT NULL
                GROUP BY project_id, normalized_hash
                HAVING n > 1
                """
            )
        ]

    return {
        "total": sum(item["n"] for item in by_status),
        "by_status": by_status,
        "by_modality": by_modality,
        "proposed": proposed,
        "trace_missing": trace_missing,
        "duplicate_groups": duplicate_groups,
    }


def make_archive_key(project_id, title, external_id, first_message):
    """Deterministic key for idempotent conversation archiving."""
    if external_id and external_id.strip():
        basis = "external|{}|{}".format(
            project_id,
            external_id.strip(),
        )
    elif first_message is not None:
        role, content = first_message
        basis = "auto|{}|{}|{}|{}".format(
            project_id,
            normalize_memory_content(title or ""),
            role.strip().casefold(),
            normalize_memory_content(content),
        )
    else:
        basis = "auto|{}|{}|empty".format(
            project_id,
            normalize_memory_content(title or ""),
        )

    return hashlib.sha256(basis.encode("utf-8")).hexdigest()


def message_fingerprint(role, content):
    """Fingerprint used to detect already stored messages."""
    basis = "{}|{}".format(
        role.strip().casefold(),
        normalize_memory_content(content),
    )
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()


@app.post("/conversations/archive")
def archive_conversation(archive: ConversationArchiveCreate):
    archive_key = make_archive_key(
        archive.project_id,
        archive.title,
        archive.external_id,
        (
            archive.messages[0].role,
            archive.messages[0].content,
        ),
    )

    added = 0
    skipped = 0
    created = False

    with get_db() as db:
        if archive.project_id is not None:
            project = db.execute(
                """
                SELECT id
                FROM projects
                WHERE id = ?
                """,
                (archive.project_id,),
            ).fetchone()

            if project is None:
                raise HTTPException(
                    status_code=404,
                    detail="Project not found",
                )

        row = db.execute(
            """
            SELECT id
            FROM conversations
            WHERE archive_key = ?
            """,
            (archive_key,),
        ).fetchone()

        if row is None:
            try:
                cursor = db.execute(
                    """
                    INSERT INTO conversations
                        (project_id, title, source, archive_key)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        archive.project_id,
                        archive.title,
                        archive.source,
                        archive_key,
                    ),
                )
                conversation_id = cursor.lastrowid
                created = True
            except sqlite3.IntegrityError:
                # A concurrent request created the same conversation.
                row = db.execute(
                    """
                    SELECT id
                    FROM conversations
                    WHERE archive_key = ?
                    """,
                    (archive_key,),
                ).fetchone()

                if row is None:
                    raise

                conversation_id = row["id"]
        else:
            conversation_id = row["id"]

        stored = db.execute(
            """
            SELECT role, content, source_fingerprint
            FROM messages
            WHERE conversation_id = ?
            ORDER BY id
            """,
            (conversation_id,),
        ).fetchall()

        remaining = {}

        for message in stored:
            fingerprint = message["source_fingerprint"] or message_fingerprint(
                message["role"],
                message["content"],
            )
            remaining[fingerprint] = remaining.get(fingerprint, 0) + 1

        try:
            for message in archive.messages:
                fingerprint = message_fingerprint(
                    message.role,
                    message.content,
                )

                if remaining.get(fingerprint, 0) > 0:
                    remaining[fingerprint] -= 1
                    skipped += 1
                    continue

                db.execute(
                    """
                    INSERT INTO messages
                        (conversation_id, role, content, source_fingerprint)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        conversation_id,
                        message.role,
                        message.content,
                        fingerprint,
                    ),
                )
                added += 1

            db.commit()

        except Exception:
            db.rollback()
            raise

        conversation = db.execute(
            """
            SELECT
                id,
                project_id,
                title,
                source,
                archive_key,
                started_at,
                ended_at
            FROM conversations
            WHERE id = ?
            """,
            (conversation_id,),
        ).fetchone()

        message_count = db.execute(
            """
            SELECT COUNT(*)
            FROM messages
            WHERE conversation_id = ?
              AND deleted_at IS NULL
            """,
            (conversation_id,),
        ).fetchone()[0]
        deleted_count = db.execute(
            """
            SELECT COUNT(*)
            FROM messages
            WHERE conversation_id = ?
              AND deleted_at IS NOT NULL
            """,
            (conversation_id,),
        ).fetchone()[0]

    if created:
        status = "created"
    elif added:
        status = "appended"
    else:
        status = "unchanged"

    return {
        "conversation_id": conversation_id,
        "status": status,
        "added_messages": added,
        "skipped_messages": skipped,
        "conversation": dict(conversation),
        "message_count": message_count,
        "deleted_count": deleted_count,
    }


@app.put("/conversations/{conversation_id}")
def update_conversation(conversation_id: int, payload: ConversationUpdate):
    values = payload.model_dump(exclude_unset=True)
    fields = []
    params = []
    for field in ("title", "source", "ended_at"):
        value = values.get(field)
        if value is not None:
            fields.append(f"{field} = ?")
            params.append(value)

    if not fields:
        raise HTTPException(status_code=400, detail="No fields to update")

    with get_db() as db:
        existing = db.execute(
            "SELECT id FROM conversations WHERE id = ?", (conversation_id,)
        ).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail="Conversation not found")

        params.append(conversation_id)
        db.execute(
            "UPDATE conversations SET " + ", ".join(fields) + " WHERE id = ?",
            params,
        )
        db.commit()

        row = db.execute(
            """
            SELECT id, project_id, title, source, started_at, ended_at
            FROM conversations
            WHERE id = ?
            """,
            (conversation_id,),
        ).fetchone()

    return dict(row)


@app.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: int):
    with get_db() as db:
        row = db.execute(
            "SELECT id FROM conversations WHERE id = ?",
            (conversation_id,),
        ).fetchone()

        if row is None:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found",
            )

        db.execute(
            "DELETE FROM conversations WHERE id = ?",
            (conversation_id,),
        )
        db.commit()

    return {
        "deleted": True,
        "conversation_id": conversation_id,
    }


@app.post("/conversations")
def create_conversation(conversation: ConversationCreate):
    with get_db() as db:
        if conversation.project_id is not None:
            project = db.execute(
                """
                SELECT id
                FROM projects
                WHERE id = ?
                """,
                (conversation.project_id,),
            ).fetchone()

            if project is None:
                raise HTTPException(
                    status_code=404,
                    detail="Project not found",
                )

        cursor = db.execute(
            """
            INSERT INTO conversations
                (project_id, title, source)
            VALUES (?, ?, ?)
            """,
            (
                conversation.project_id,
                conversation.title,
                conversation.source,
            ),
        )
        db.commit()

        row = db.execute(
            """
            SELECT id, project_id, title, source,
                   started_at, ended_at
            FROM conversations
            WHERE id = ?
            """,
            (cursor.lastrowid,),
        ).fetchone()

    return dict(row)


@app.post("/conversations/{conversation_id}/messages")
def create_message(
    conversation_id: int,
    message: MessageCreate,
):
    with get_db() as db:
        conversation = db.execute(
            """
            SELECT id
            FROM conversations
            WHERE id = ?
            """,
            (conversation_id,),
        ).fetchone()

        if conversation is None:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found",
            )

        fingerprint = message_fingerprint(message.role, message.content)
        cursor = db.execute(
            """
            INSERT INTO messages
                (conversation_id, role, content, source_fingerprint)
            VALUES (?, ?, ?, ?)
            """,
            (
                conversation_id,
                message.role,
                message.content,
                fingerprint,
            ),
        )
        db.commit()

        row = db.execute(
            """
            SELECT *
            FROM messages
            WHERE id = ?
            """,
            (cursor.lastrowid,),
        ).fetchone()

    return dict(row)


@app.put("/conversations/{conversation_id}/messages/{message_id}")
def update_message(
    conversation_id: int,
    message_id: int,
    payload: MessageUpdate,
):
    values = payload.model_dump(exclude_unset=True)

    with get_db() as db:
        row = db.execute(
            """
            SELECT *
            FROM messages
            WHERE id = ? AND conversation_id = ?
            """,
            (message_id, conversation_id),
        ).fetchone()

        if row is None:
            raise HTTPException(status_code=404, detail="Message not found")

        if row["deleted_at"]:
            raise HTTPException(
                status_code=409,
                detail="Message is deleted; restore it before editing",
            )

        expected = values.get("expected_updated_at")
        if expected is not None and expected != row["updated_at"]:
            raise HTTPException(
                status_code=409,
                detail={
                    "error": "Message was modified",
                    "current": dict(row),
                },
            )

        expected_revision = values.get("expected_revision")
        if expected_revision is not None and expected_revision != row["revision"]:
            raise HTTPException(
                status_code=409,
                detail={
                    "error": "Message was modified",
                    "current": dict(row),
                },
            )

        new_role = values.get("role", row["role"])
        new_content = values.get("content", row["content"])

        if new_role == row["role"] and new_content == row["content"]:
            return dict(row)

        source_fingerprint = row["source_fingerprint"] or message_fingerprint(
            row["role"],
            row["content"],
        )

        db.execute(
            """
            INSERT INTO message_revisions
                (message_id, revision, role, content, edited_at, edited_by, reason)
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP, ?, ?)
            """,
            (
                message_id,
                row["revision"],
                row["role"],
                row["content"],
                values.get("edited_by") or "web",
                values.get("reason"),
            ),
        )

        db.execute(
            """
            UPDATE messages
            SET role = ?,
                content = ?,
                source_fingerprint = ?,
                revision = revision + 1,
                edited_at = CURRENT_TIMESTAMP,
                edited_by = ?,
                manual_override = 1,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (
                new_role,
                new_content,
                source_fingerprint,
                values.get("edited_by") or "web",
                message_id,
            ),
        )
        db.commit()

        updated = db.execute(
            """
            SELECT *
            FROM messages
            WHERE id = ?
            """,
            (message_id,),
        ).fetchone()

    return dict(updated)


@app.delete("/conversations/{conversation_id}/messages/{message_id}")
def delete_message(
    conversation_id: int,
    message_id: int,
    deleted_by: str | None = Query(default=None, max_length=100),
):
    with get_db() as db:
        existing = db.execute(
            """
            SELECT id, deleted_at
            FROM messages
            WHERE id = ? AND conversation_id = ?
            """,
            (message_id, conversation_id),
        ).fetchone()

        if existing is None:
            raise HTTPException(status_code=404, detail="Message not found")

        if existing["deleted_at"] is None:
            db.execute(
                """
                UPDATE messages
                SET deleted_at = CURRENT_TIMESTAMP,
                    deleted_by = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (deleted_by or "web", message_id),
            )
            db.commit()

    return {
        "deleted": True,
        "soft": True,
        "id": message_id,
        "restorable": True,
    }


@app.post("/conversations/{conversation_id}/messages/{message_id}/restore")
def restore_message(conversation_id: int, message_id: int):
    with get_db() as db:
        existing = db.execute(
            """
            SELECT id
            FROM messages
            WHERE id = ? AND conversation_id = ?
            """,
            (message_id, conversation_id),
        ).fetchone()

        if existing is None:
            raise HTTPException(status_code=404, detail="Message not found")

        db.execute(
            """
            UPDATE messages
            SET deleted_at = NULL,
                deleted_by = NULL,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (message_id,),
        )
        db.commit()

        row = db.execute(
            """
            SELECT *
            FROM messages
            WHERE id = ?
            """,
            (message_id,),
        ).fetchone()

    return dict(row)


@app.get("/conversations/{conversation_id}/messages/{message_id}/revisions")
def list_message_revisions(conversation_id: int, message_id: int):
    with get_db() as db:
        current = db.execute(
            """
            SELECT *
            FROM messages
            WHERE id = ? AND conversation_id = ?
            """,
            (message_id, conversation_id),
        ).fetchone()

        if current is None:
            raise HTTPException(status_code=404, detail="Message not found")

        revisions = db.execute(
            """
            SELECT id, message_id, revision, role, content, edited_at, edited_by, reason
            FROM message_revisions
            WHERE message_id = ?
            ORDER BY revision DESC, id DESC
            """,
            (message_id,),
        ).fetchall()

    return {
        "message": dict(current),
        "revisions": [dict(row) for row in revisions],
    }


@app.get("/conversations")
def list_conversations(
    project_id: int | None = None,
    limit: int = Query(default=20, ge=1, le=100),
):
    query = """
        SELECT
            id,
            project_id,
            title,
            source,
            started_at,
            ended_at
        FROM conversations
        WHERE 1=1
    """

    params = []

    if project_id is not None:
        query += " AND project_id = ?"
        params.append(project_id)

    query += """
        ORDER BY id DESC
        LIMIT ?
    """

    params.append(limit)

    with get_db() as db:
        rows = db.execute(query, params).fetchall()

    return {
        "count": len(rows),
        "conversations": [dict(row) for row in rows],
    }


@app.get("/conversations/{conversation_id}")
def get_conversation(
    conversation_id: int,
    limit: int = Query(default=0, ge=0, le=2000),
    before_id: int | None = None,
    include_deleted: bool = False,
):
    with get_db() as db:
        conversation = db.execute(
            """
            SELECT
                id,
                project_id,
                title,
                source,
                started_at,
                ended_at
            FROM conversations
            WHERE id = ?
            """,
            (conversation_id,),
        ).fetchone()

        if conversation is None:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found",
            )

        where = "conversation_id = ?"
        params = [conversation_id]
        if not include_deleted:
            where += " AND deleted_at IS NULL"
        if before_id is not None:
            where += " AND id < ?"
            params.append(before_id)

        columns = """
            id, conversation_id, role, content, source_fingerprint,
            revision, created_at, updated_at, edited_at, edited_by,
            manual_override, deleted_at, deleted_by
        """

        if limit > 0:
            rows = db.execute(
                "SELECT " + columns + " FROM messages WHERE " + where +
                " ORDER BY id DESC LIMIT ?",
                params + [limit],
            ).fetchall()
            rows = list(reversed(rows))
            has_more = False
            if rows:
                oldest = rows[0]["id"]
                more_params = [conversation_id]
                more_where = "conversation_id = ?"
                if not include_deleted:
                    more_where += " AND deleted_at IS NULL"
                more_where += " AND id < ?"
                more_params.append(oldest)
                has_more = db.execute(
                    "SELECT 1 FROM messages WHERE " + more_where + " LIMIT 1",
                    more_params,
                ).fetchone() is not None
        else:
            rows = db.execute(
                "SELECT " + columns + " FROM messages WHERE " + where +
                " ORDER BY id",
                params,
            ).fetchall()
            has_more = False

        total_params = [conversation_id]
        total_where = "conversation_id = ?"
        if not include_deleted:
            total_where += " AND deleted_at IS NULL"
        total = db.execute(
            "SELECT COUNT(*) FROM messages WHERE " + total_where,
            total_params,
        ).fetchone()[0]
        deleted_count = db.execute(
            "SELECT COUNT(*) FROM messages WHERE conversation_id = ? AND deleted_at IS NOT NULL",
            (conversation_id,),
        ).fetchone()[0]

    messages = [dict(row) for row in rows]
    return {
        "conversation": dict(conversation),
        "messages": messages,
        "total": total,
        "deleted_count": deleted_count,
        "has_more": has_more,
        "next_before_id": messages[0]["id"] if messages else None,
    }


# ---------------------------------------------------------
# Project context
# ---------------------------------------------------------


@app.get("/projects/{project_id}/memories")
def project_memories(
    project_id: int,
    limit: int = Query(default=50, ge=1, le=200),
):
    with get_db() as db:
        project = db.execute(
            """
            SELECT id, name, description, status
            FROM projects
            WHERE id = ?
            """,
            (project_id,),
        ).fetchone()

        if project is None:
            raise HTTPException(
                status_code=404,
                detail="Project not found",
            )

        rows = db.execute(
            """
            SELECT *
            FROM memories
            WHERE project_id = ?
              AND status = 'confirmed'
              AND (expires_at IS NULL OR expires_at > CURRENT_TIMESTAMP)
            ORDER BY
                priority_score DESC,
                updated_at DESC,
                id DESC
            LIMIT ?
            """,
            (project_id, limit),
        ).fetchall()

    return {
        "project": dict(project),
        "count": len(rows),
        "memories": [dict(row) for row in rows],
    }



@app.get("/projects/{project_id}/context/summary")
def project_context_summary(
    project_id: int,
    limit: int = Query(default=20, ge=1, le=100),
):
    with get_db() as db:
        project = db.execute(
            """
            SELECT
                id,
                name,
                description,
                status
            FROM projects
            WHERE id = ?
            """,
            (project_id,),
        ).fetchone()

        if project is None:
            raise HTTPException(
                status_code=404,
                detail="Project not found",
            )

        memories = db.execute(
            """
            SELECT *
            FROM memories
            WHERE project_id = ?
              AND status = 'confirmed'
              AND (expires_at IS NULL OR expires_at > CURRENT_TIMESTAMP)
            ORDER BY
                priority_score DESC,
                updated_at DESC,
                id DESC
            LIMIT ?
            """,
            (project_id, limit),
        ).fetchall()

        conversations = db.execute(
            """
            SELECT
                id,
                title,
                source,
                started_at,
                ended_at
            FROM conversations
            WHERE project_id = ?
            ORDER BY id DESC
            LIMIT 5
            """,
            (project_id,),
        ).fetchall()

    sections = []

    sections.append(f"PROJECT: {project['name']}")

    if project["description"]:
        sections.append(f"DESCRIPTION: {project['description']}")

    sections.append(f"STATUS: {project['status']}")

    if memories:
        sections.append("\nLONG-TERM MEMORY:")

        for memory in memories:
            sections.append(
                f"- [{memory['type']}] "
                f"{memory['content']} "
                f"(priority={memory['priority_score']}, "
                f"confidence={memory['confidence']})"
            )
    else:
        sections.append("\nLONG-TERM MEMORY:\n- None")

    if conversations:
        sections.append("\nRECENT CONVERSATIONS:")

        for conversation in conversations:
            sections.append(
                f"- {conversation['title']} "
                f"(id={conversation['id']}, "
                f"source={conversation['source']})"
            )

    summary = "\n".join(sections)

    return {
        "project": dict(project),
        "memory_count": len(memories),
        "conversation_count": len(conversations),
        "summary": summary,
        "memories": [dict(row) for row in memories],
        "conversations": [dict(row) for row in conversations],
    }



@app.get("/projects/{project_id}/context/compact")
def project_context_compact(
    project_id: int,
    limit: int = Query(default=20, ge=1, le=100),
):
    with get_db() as db:
        project = db.execute(
            """
            SELECT id, name, description, status
            FROM projects
            WHERE id = ?
            """,
            (project_id,),
        ).fetchone()

        if project is None:
            raise HTTPException(
                status_code=404,
                detail="Project not found",
            )

        memories = db.execute(
            """
            SELECT *
            FROM memories
            WHERE project_id = ?
              AND status = 'confirmed'
              AND (expires_at IS NULL OR expires_at > CURRENT_TIMESTAMP)
            ORDER BY
                priority_score DESC,
                updated_at DESC,
                id DESC
            LIMIT ?
            """,
            (project_id, limit),
        ).fetchall()

    sections = [
        f"PROJECT: {project['name']}",
        f"STATUS: {project['status']}",
    ]

    if project["description"]:
        sections.append(f"DESCRIPTION: {project['description']}")

    groups = {
        "goal": [],
        "constraint": [],
        "decision": [],
        "config": [],
        "preference": [],
        "fact": [],
    }

    for memory in memories:
        memory_type = memory["type"]
        if memory_type in groups:
            groups[memory_type].append(memory["content"])
        else:
            groups.setdefault(memory_type, []).append(memory["content"])

    labels = {
        "goal": "GOALS",
        "constraint": "CONSTRAINTS",
        "decision": "DECISIONS",
        "config": "CURRENT CONFIG",
        "preference": "PREFERENCES",
        "fact": "FACTS",
    }

    for memory_type, label in labels.items():
        items = groups.get(memory_type, [])
        if items:
            sections.append(f"\n{label}:")
            for item in items:
                sections.append(f"• {item}")

    compact = "\n".join(sections)

    return {
        "project_id": project_id,
        "memory_count": len(memories),
        "context": compact,
    }


@app.get("/projects/{project_id}/context")
def get_project_context(
    project_id: int,
    memory_limit: int = Query(default=20, ge=1, le=100),
    event_limit: int = Query(default=20, ge=1, le=100),
    conversation_limit: int = Query(default=5, ge=1, le=20),
):
    with get_db() as db:

        project = db.execute(
            """
            SELECT
                id,
                name,
                description,
                status,
                created_at,
                updated_at
            FROM projects
            WHERE id = ?
            """,
            (project_id,),
        ).fetchone()

        if project is None:
            raise HTTPException(
                status_code=404,
                detail="Project not found",
            )

        memories = db.execute(
            """
            SELECT *
            FROM memories
            WHERE project_id = ?
              AND status = 'confirmed'
              AND (
                    expires_at IS NULL
                    OR expires_at >= CURRENT_TIMESTAMP
                  )
            ORDER BY importance DESC, id DESC
            LIMIT ?
            """,
            (project_id, memory_limit),
        ).fetchall()

        events = db.execute(
            """
            SELECT
                id,
                event_type,
                content,
                source,
                created_at
            FROM events
            WHERE project_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (project_id, event_limit),
        ).fetchall()

        conversations = db.execute(
            """
            SELECT
                id,
                title,
                source,
                started_at,
                ended_at
            FROM conversations
            WHERE project_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (project_id, conversation_limit),
        ).fetchall()

        conversation_data = []

        for conversation in conversations:
            messages = db.execute(
                """
                SELECT
                    id,
                    role,
                    content,
                    created_at
                FROM messages
                WHERE conversation_id = ?
                ORDER BY id
                """,
                (conversation["id"],),
            ).fetchall()

            conversation_data.append({
                **dict(conversation),
                "messages": [dict(message) for message in messages],
            })

    return {
        "project": dict(project),
        "memories": [dict(row) for row in memories],
        "events": [dict(row) for row in events],
        "conversations": conversation_data,
    }


class CaptureRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20000)
    title: str | None = Field(default=None, max_length=300)
    url: str | None = Field(default=None, max_length=2000)
    project_id: int | None = None
    project_name: str | None = Field(default=None, min_length=1, max_length=100)
    type: str = Field(default="fact", max_length=30)


@app.post("/capture")
def capture_selection(payload: CaptureRequest):
    """Save a browser selection into a project (create the project on demand)."""
    with get_db() as db:
        project_id = payload.project_id

        if project_id is not None:
            project = db.execute(
                "SELECT id FROM projects WHERE id = ?", (project_id,)
            ).fetchone()
            if project is None:
                raise HTTPException(status_code=404, detail="Project not found")
        elif payload.project_name:
            name = payload.project_name.strip()
            project = db.execute(
                "SELECT id FROM projects WHERE lower(name) = lower(?) LIMIT 1",
                (name,),
            ).fetchone()
            if project:
                project_id = project["id"]
            else:
                description = (
                    "Создан из браузера"
                    if re.search(r"[А-Яа-яЁё]", name)
                    else "Created from the browser"
                )
                cursor = db.execute(
                    "INSERT INTO projects (name, description) VALUES (?, ?)",
                    (name, description),
                )
                project_id = cursor.lastrowid
        else:
            raise HTTPException(
                status_code=400, detail="project_id or project_name is required"
            )

        content = payload.text.strip()
        normalized = normalize_memory_content(content)
        hashed = hashlib.sha256(normalized.encode("utf-8")).hexdigest()

        existing = db.execute(
            """
            SELECT *
            FROM memories
            WHERE project_id = ? AND normalized_hash = ?
            LIMIT 1
            """,
            (project_id, hashed),
        ).fetchone()

        if existing:
            row = db.execute(
                "SELECT * FROM memories WHERE id = ?", (existing["id"],)
            ).fetchone()
            return {"status": "duplicate", "memory": dict(row)}

        cursor = db.execute(
            """
            INSERT INTO memories
                (project_id, type, content, title, url, source,
                 importance, confidence, status, modality, normalized_hash)
            VALUES (?, ?, ?, ?, ?, 'capture', 5, 10, 'confirmed', 'assertion', ?)
            """,
            (project_id, payload.type, content, payload.title, payload.url, hashed),
        )
        db.commit()

        row = db.execute(
            "SELECT * FROM memories WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()

    return {"status": "created", "memory": dict(row)}


# ---------------------------------------------------------
# Settings, triggers, project cleanup
# ---------------------------------------------------------


class SettingsUpdate(BaseModel):
    language: str | None = None
    ai_agent: str | None = None
    onboarding_done: bool | None = None
    triggers_enabled: bool | None = None
    extension_installed: bool | None = None


class TriggerRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20000)
    project_id: int | None = None


def mcp_config():
    python = sys.executable
    if python.lower().endswith("pythonw.exe"):
        candidate = python[: -len("pythonw.exe")] + "python.exe"
        if os.path.exists(candidate):
            python = candidate
    server = str(BASE_DIR / "mcp" / "server.py")
    return {
        "command": python,
        "args": [server],
        "env": {"MEMORY_API": f"http://127.0.0.1:{os.environ.get('MEMORY_PORT', '8002')}"},
    }


@app.get("/settings")
def read_settings():
    with get_db() as db:
        data = settings_store.get_settings(db)
    return {
        "settings": data,
        "ai_agents": settings_store.AI_AGENTS,
        "languages": settings_store.LANGUAGES,
        "mcp": mcp_config(),
        "extension": {
            "available": (BASE_DIR / "extension").is_dir(),
            "url": "/extension.zip",
        },
    }


@app.get("/extension.zip")
def download_extension():
    folder = BASE_DIR / "extension"
    if not folder.is_dir():
        raise HTTPException(status_code=404, detail="Extension bundle not found")

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                archive.write(
                    path, "memory-v2-extension/" + path.relative_to(folder).as_posix()
                )
    buffer.seek(0)

    return StreamingResponse(
        buffer,
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="MemoryV2-extension.zip"'
        },
    )


@app.put("/settings")
def write_settings(payload: SettingsUpdate):
    values = payload.model_dump(exclude_none=True)
    try:
        with get_db() as db:
            data = settings_store.update_settings(db, values)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    return {"settings": data}


@app.post("/triggers/preview")
def preview_triggers(payload: TriggerRequest):
    actions = triggers.parse(payload.text)
    projects = []
    memories = []
    for action in actions:
        if action["action"] == "project":
            projects.append(action["name"])
        else:
            memories.append(action)
    return {
        "actions": actions,
        "projects": list(dict.fromkeys(projects)),
        "memories": memories,
        "count": len(actions),
    }


@app.post("/triggers/apply")
def apply_triggers(payload: TriggerRequest):
    actions = triggers.parse(payload.text)
    if not actions:
        return {"actions": [], "projects": [], "memories": [], "count": 0}

    with get_db() as db:
        if payload.project_id is not None:
            project = db.execute(
                "SELECT id FROM projects WHERE id = ?", (payload.project_id,)
            ).fetchone()
            if project is None:
                raise HTTPException(status_code=404, detail="Project not found")
        report = triggers.apply(db, actions, payload.project_id)
        db.commit()

    return {
        "actions": actions,
        "projects": report["projects"],
        "memories": report["memories"],
        "count": len(actions),
    }


@app.put("/projects/{project_id}")
def update_project(project_id: int, payload: ProjectUpdate):
    values = payload.model_dump(exclude_unset=True)
    fields = []
    params = []
    for field in ("name", "description", "status"):
        value = values.get(field)
        if value is not None:
            fields.append(f"{field} = ?")
            params.append(value)

    if not fields:
        raise HTTPException(status_code=400, detail="No fields to update")

    with get_db() as db:
        existing = db.execute(
            "SELECT id FROM projects WHERE id = ?", (project_id,)
        ).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail="Project not found")

        params.append(project_id)
        try:
            db.execute(
                "UPDATE projects SET "
                + ", ".join(fields)
                + ", updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                params,
            )
            db.commit()
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=409, detail="Project name already exists")

        row = db.execute(
            """
            SELECT id, name, description, status, created_at, updated_at
            FROM projects
            WHERE id = ?
            """,
            (project_id,),
        ).fetchone()

    return dict(row)




@app.get("/projects/{project_id}/export.json")
def export_project_json(project_id: int):
    """Machine-readable project export (project, memories, branches, messages)."""
    with get_db() as db:
        project = db.execute(
            "SELECT * FROM projects WHERE id = ?",
            (project_id,),
        ).fetchone()
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")

        memories = db.execute(
            "SELECT * FROM memories WHERE project_id = ? ORDER BY id",
            (project_id,),
        ).fetchall()
        conversations = db.execute(
            "SELECT * FROM conversations WHERE project_id = ? ORDER BY id",
            (project_id,),
        ).fetchall()

        payload_conversations = []
        for conversation in conversations:
            messages = db.execute(
                """
                SELECT id, conversation_id, role, content, source_fingerprint,
                       revision, created_at, updated_at, edited_at, edited_by,
                       manual_override, deleted_at, deleted_by
                FROM messages
                WHERE conversation_id = ?
                ORDER BY id
                """,
                (conversation["id"],),
            ).fetchall()
            item = dict(conversation)
            item["messages"] = [dict(row) for row in messages]
            payload_conversations.append(item)

    return {
        "schema": "memory-v2",
        "schema_version": "2.1",
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "project": dict(project),
        "memories": [dict(row) for row in memories],
        "conversations": payload_conversations,
    }

@app.get("/projects/{project_id}/export.txt")
def export_project_txt(project_id: int):
    """Human-readable text export of one project (memories and conversations)."""
    with get_db() as db:
        project = db.execute(
            "SELECT * FROM projects WHERE id = ?", (project_id,)
        ).fetchone()
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")

        memories = db.execute(
            "SELECT * FROM memories WHERE project_id = ? ORDER BY type, id",
            (project_id,),
        ).fetchall()
        conversations = db.execute(
            "SELECT * FROM conversations WHERE project_id = ? ORDER BY id",
            (project_id,),
        ).fetchall()
        messages = {}
        for conversation in conversations:
            messages[conversation["id"]] = db.execute(
                "SELECT * FROM messages WHERE conversation_id = ? ORDER BY id",
                (conversation["id"],),
            ).fetchall()

    lines = [
        "Memory v2.0 — экспорт проекта",
        "=" * 64,
        f"Проект: {project['name']}",
        f"ID: {project['id']}",
        f"Описание: {project['description'] or '—'}",
        f"Статус: {project['status']}",
        f"Экспорт: {datetime.now():%Y-%m-%d %H:%M}",
        "",
        f"=== ПАМЯТЬ ({len(memories)}) ===",
        "",
    ]

    if not memories:
        lines.append("(пусто)")
    for memory in memories:
        lines.append(f"[{memory['type']}] id={memory['id']} "
                     f"важность={memory['importance']}/10 уверенность={memory['confidence']}/10 "
                     f"статус={memory['status']}")
        if memory["title"]:
            lines.append(f"Заголовок: {memory['title']}")
        lines.append(memory["content"])
        if memory["url"]:
            lines.append(f"Ссылка: {memory['url']}")
        lines.append(f"Создано: {memory['created_at']}  Обновлено: {memory['updated_at']}")
        lines.append("")

    lines.extend(["", f"=== БЕСЕДЫ ({len(conversations)}) ===", ""])
    if not conversations:
        lines.append("(пусто)")

    for conversation in conversations:
        lines.append("-" * 64)
        lines.append(
            f"Беседа: {conversation['title'] or 'Без названия'} "
            f"(id={conversation['id']}, источник={conversation['source'] or '—'})"
        )
        lines.append(f"Начало: {conversation['started_at']}")
        lines.append("")
        for message in messages.get(conversation["id"], []):
            lines.append(f"[{message['role']}] {message['created_at']}")
            lines.append(message["content"])
            lines.append("")

    text = "\n".join(lines).rstrip() + "\n"
    return PlainTextResponse(
        text,
        media_type="text/plain; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="memory-project-{project_id}.txt"'
        },
    )


@app.delete("/projects/{project_id}")
def delete_project(project_id: int):
    with get_db() as db:
        project = db.execute(
            "SELECT id FROM projects WHERE id = ?", (project_id,)
        ).fetchone()
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")

        conversation_ids = [
            row["id"]
            for row in db.execute(
                "SELECT id FROM conversations WHERE project_id = ?", (project_id,)
            ).fetchall()
        ]
        db.execute("DELETE FROM memories WHERE project_id = ?", (project_id,))
        db.execute("DELETE FROM events WHERE project_id = ?", (project_id,))
        for conversation_id in conversation_ids:
            db.execute("DELETE FROM messages WHERE conversation_id = ?", (conversation_id,))
        db.execute("DELETE FROM conversations WHERE project_id = ?", (project_id,))
        db.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        db.commit()

    return {"deleted": True, "id": project_id, "conversations": len(conversation_ids)}


# ---------------------------------------------------------
# Diagnostics
# ---------------------------------------------------------




@app.post("/backup")
def create_backup():
    """Create a consistent SQLite backup in MEMORY_BACKUP_DIR."""
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = BACKUP_DIR / ("memory_v2-%s.db" % stamp)
    with get_db() as db:
        destination = sqlite3.connect(target)
        try:
            db.backup(destination)
        finally:
            destination.close()

    check = sqlite3.connect(target)
    try:
        integrity = check.execute("pragma integrity_check").fetchone()[0]
        counts = check.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM projects),
                (SELECT COUNT(*) FROM conversations),
                (SELECT COUNT(*) FROM messages),
                (SELECT COUNT(*) FROM memories)
            """
        ).fetchone()
    finally:
        check.close()

    return {
        "status": "ok",
        "path": str(target),
        "bytes": target.stat().st_size,
        "integrity": integrity,
        "projects": counts[0],
        "conversations": counts[1],
        "messages": counts[2],
        "memories": counts[3],
    }


@app.get("/diagnostics")
def diagnostics():
    directory = Path(os.environ.get("MEMORY_LOG_DIR") or (BASE_DIR / "logs"))

    info = {
        "service": "memory-api",
        "version": "2.1.0",
        "python": platform.python_version(),
        "sqlite": sqlite3.sqlite_version,
        "platform": platform.platform(),
        "uptime_seconds": round(time.time() - PROCESS_STARTED, 1),
        "db": {"path": str(DB_PATH), "exists": DB_PATH.exists()},
        "logs": {},
        "counts": {},
        "last_errors": [],
    }

    try:
        if DB_PATH.exists():
            info["db"]["size_bytes"] = DB_PATH.stat().st_size
    except OSError:
        pass

    try:
        connection = sqlite3.connect(DB_PATH)
        try:
            for table in ("projects", "conversations", "messages", "memories"):
                info["counts"][table] = connection.execute(
                    f"select count(*) from {table}"
                ).fetchone()[0]
        finally:
            connection.close()
    except sqlite3.Error as error:
        info["counts"]["error"] = str(error)

    for name in ("api.log", "error.log"):
        path = directory / name
        entry = {"path": str(path), "exists": path.exists()}
        try:
            if path.exists():
                entry["size_bytes"] = path.stat().st_size
        except OSError:
            pass
        info["logs"][name] = entry

    error_log = directory / "error.log"
    try:
        if error_log.exists():
            lines = error_log.read_text(encoding="utf-8", errors="replace").splitlines()
            info["last_errors"] = lines[-20:]
    except OSError:
        pass

    return info


# ---------------------------------------------------------
# Web UI (static, no build step)
# ---------------------------------------------------------

WEB_DIR = BASE_DIR / "web"

if WEB_DIR.is_dir():

    @app.get("/ui", include_in_schema=False)
    def ui_redirect():
        return RedirectResponse(url="/ui/")

    app.mount("/ui", StaticFiles(directory=str(WEB_DIR), html=True), name="web-ui")
