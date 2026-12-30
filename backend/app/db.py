"""SQLite schema and connection."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    is_admin INTEGER NOT NULL DEFAULT 0,
    memory TEXT NOT NULL DEFAULT '',      -- summary of older messages
    memory_until INTEGER NOT NULL DEFAULT 0,  -- last message id the summary covers
    resume_profile TEXT,                  -- JSON skills profile, never the resume
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS logins (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    started_at TEXT NOT NULL,
    last_active_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id),
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    text TEXT NOT NULL,
    reply_to INTEGER REFERENCES messages(id),  -- the question this answers
    extra TEXT,                                -- JSON: sources, job cards
    created_at TEXT NOT NULL
);
-- One row per model call. message_id is the user's question, so cost can be
-- added up by step, by question and by conversation.
CREATE TABLE IF NOT EXISTS usage (
    id INTEGER PRIMARY KEY,
    conversation_id INTEGER REFERENCES conversations(id),
    message_id INTEGER REFERENCES messages(id),
    step TEXT NOT NULL,
    model TEXT NOT NULL,
    input_tokens INTEGER NOT NULL,
    cached_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,            -- includes thinking tokens
    cost_usd REAL NOT NULL,
    is_estimate INTEGER NOT NULL DEFAULT 0,    -- 1 when tokens were not reported
    latency_ms INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
-- Human feedback and AI sentiment stay in separate tables, so the dashboard
-- can never mix them up.
CREATE TABLE IF NOT EXISTS human_feedback (
    message_id INTEGER PRIMARY KEY REFERENCES messages(id),
    rating TEXT NOT NULL CHECK (rating IN ('happy', 'neutral', 'not_happy')),
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ai_labels (
    message_id INTEGER PRIMARY KEY REFERENCES messages(id),
    question_type TEXT NOT NULL,
    sentiment TEXT NOT NULL CHECK (sentiment IN ('happy', 'neutral', 'not_happy')),
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS unanswered (
    message_id INTEGER PRIMARY KEY REFERENCES messages(id),
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS kb_chunks (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL,
    text TEXT NOT NULL,
    embedding TEXT NOT NULL,                   -- JSON list, length 1
    version TEXT NOT NULL                      -- hash of the chunk file and model
);
CREATE VIRTUAL TABLE IF NOT EXISTS kb_words USING fts5(source, text, tokenize = 'porter');
CREATE INDEX IF NOT EXISTS conversations_by_user ON conversations(user_id, id);
CREATE INDEX IF NOT EXISTS messages_by_conversation ON messages(conversation_id, id);
CREATE INDEX IF NOT EXISTS usage_by_message ON usage(message_id);
CREATE INDEX IF NOT EXISTS usage_by_time ON usage(created_at);
CREATE INDEX IF NOT EXISTS usage_by_conversation ON usage(conversation_id);
CREATE INDEX IF NOT EXISTS messages_by_question ON messages(reply_to);
"""


def now() -> datetime:
    return datetime.now(timezone.utc)


@contextmanager
def connect():
    """Open a connection, commit on success, roll back on error, always close."""
    db = sqlite3.connect(config.DB_PATH, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    try:
        with db:
            yield db
    finally:
        db.close()


def init() -> None:
    with connect() as db:
        db.execute("PRAGMA journal_mode = WAL")
        db.executescript(SCHEMA)
