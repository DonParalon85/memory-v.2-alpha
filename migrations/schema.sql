CREATE TABLE projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    description TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER,
    title TEXT,
    source TEXT,
    started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ended_at TEXT, archive_key TEXT,
    FOREIGN KEY (project_id)
        REFERENCES projects(id)
        ON DELETE SET NULL
);
CREATE TABLE events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER,
    event_type TEXT NOT NULL,
    content TEXT NOT NULL,
    source TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (project_id)
        REFERENCES projects(id)
        ON DELETE SET NULL
);
CREATE TABLE memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER,
    type TEXT NOT NULL,
    content TEXT NOT NULL,
    title TEXT,
    url TEXT,
    source TEXT,
    importance INTEGER NOT NULL DEFAULT 5
        CHECK (importance BETWEEN 1 AND 10),
    confidence INTEGER NOT NULL DEFAULT 10
        CHECK (confidence BETWEEN 1 AND 10),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at TEXT, status TEXT NOT NULL DEFAULT 'proposed', modality TEXT NOT NULL DEFAULT 'assertion', source_message_id INTEGER, source_role TEXT, quote TEXT, normalized_hash TEXT, supersedes_id INTEGER,
    FOREIGN KEY (project_id)
        REFERENCES projects(id)
        ON DELETE SET NULL
);
CREATE VIRTUAL TABLE memories_fts USING fts5(
    content,
    content='memories',
    content_rowid='id'
);
CREATE VIRTUAL TABLE memories_fts_norm
        USING fts5(
            content,
            tokenize='unicode61 remove_diacritics 2'
        );
CREATE TABLE messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    source_fingerprint TEXT,
    revision INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    edited_at TEXT,
    edited_by TEXT,
    manual_override INTEGER NOT NULL DEFAULT 0,
    deleted_at TEXT,
    deleted_by TEXT,
    FOREIGN KEY (conversation_id)
        REFERENCES conversations(id)
        ON DELETE CASCADE
);
CREATE TABLE message_revisions (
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
);
CREATE INDEX idx_messages_revisions_message
ON message_revisions(message_id, revision);
CREATE INDEX idx_messages_source_fingerprint
ON messages(conversation_id, source_fingerprint);
CREATE INDEX idx_messages_deleted
ON messages(conversation_id, deleted_at);
CREATE VIRTUAL TABLE messages_fts
        USING fts5(
            content,
            tokenize='unicode61 remove_diacritics 2'
        );
CREATE UNIQUE INDEX idx_conversations_archive_key
        ON conversations(archive_key)
        WHERE archive_key IS NOT NULL
        ;
CREATE INDEX idx_events_created
ON events(created_at);
CREATE INDEX idx_events_project
ON events(project_id);
CREATE INDEX idx_memories_importance
ON memories(importance);
CREATE INDEX idx_memories_project
ON memories(project_id);
CREATE UNIQUE INDEX idx_memories_project_hash
        ON memories(project_id, normalized_hash)
        ;
CREATE INDEX idx_memories_status
        ON memories(status)
        ;
CREATE INDEX idx_memories_type
ON memories(type);
CREATE INDEX idx_messages_conversation
ON messages(conversation_id);
CREATE TRIGGER conversations_bd BEFORE DELETE ON conversations BEGIN
    DELETE FROM messages_fts
    WHERE rowid IN (
        SELECT id FROM messages WHERE conversation_id = old.id
    );
END;
CREATE TRIGGER memories_ad AFTER DELETE ON memories BEGIN
    INSERT INTO memories_fts(memories_fts, rowid, content)
    VALUES ('delete', old.id, old.content);

    DELETE FROM memories_fts_norm WHERE rowid = old.id;
END;
CREATE TRIGGER memories_ai AFTER INSERT ON memories BEGIN
    INSERT INTO memories_fts(rowid, content)
    VALUES (new.id, new.content);

    INSERT INTO memories_fts_norm(rowid, content)
    VALUES (new.id, memory_norm(new.content));
END;
CREATE TRIGGER memories_au AFTER UPDATE OF content ON memories BEGIN
    INSERT INTO memories_fts(memories_fts, rowid, content)
    VALUES ('delete', old.id, old.content);

    INSERT INTO memories_fts(rowid, content)
    VALUES (new.id, new.content);

    DELETE FROM memories_fts_norm WHERE rowid = old.id;

    INSERT INTO memories_fts_norm(rowid, content)
    VALUES (new.id, memory_norm(new.content));
END;
CREATE TRIGGER messages_ad AFTER DELETE ON messages BEGIN
    DELETE FROM messages_fts WHERE rowid = old.id;
END;
CREATE TRIGGER messages_ai AFTER INSERT ON messages BEGIN
    INSERT INTO messages_fts(rowid, content)
    VALUES (new.id, memory_norm(new.content));
END;
CREATE TRIGGER messages_au AFTER UPDATE OF content ON messages BEGIN
    DELETE FROM messages_fts WHERE rowid = old.id;

    INSERT INTO messages_fts(rowid, content)
    VALUES (new.id, memory_norm(new.content));
END;

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
