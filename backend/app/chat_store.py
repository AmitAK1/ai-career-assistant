"""Chat history. The user sees one continuous chat; inside, it is divided into
conversations whenever there is a long gap between messages."""
import json
from datetime import datetime, timedelta

from . import config
from .db import connect, now


def add_user_message(user_id: int, text: str, at: datetime | None = None) -> tuple[int, int]:
    """Save a user's message. Returns (conversation_id, message_id)."""
    at = at or now()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")  # two quick messages must not both start one
        last = db.execute(
            """SELECT id, last_active_at FROM conversations
               WHERE user_id = ? ORDER BY id DESC LIMIT 1""",
            (user_id,),
        ).fetchone()
        if last and at - datetime.fromisoformat(last["last_active_at"]) < config.CONVERSATION_GAP:
            conversation_id = last["id"]
        else:
            conversation_id = db.execute(
                "INSERT INTO conversations (user_id, started_at, last_active_at) VALUES (?, ?, ?)",
                (user_id, at.isoformat(), at.isoformat()),
            ).lastrowid
        return conversation_id, _insert(db, conversation_id, "user", text, at)


def add_reply(conversation_id: int, question_id: int, text: str, extra: dict | None = None,
              at: datetime | None = None) -> int:
    with connect() as db:
        return _insert(db, conversation_id, "assistant", text, at or now(), question_id, extra)


def _insert(db, conversation_id, role, text, at, reply_to=None, extra=None) -> int:
    db.execute("UPDATE conversations SET last_active_at = ? WHERE id = ?",
               (at.isoformat(), conversation_id))
    return db.execute(
        """INSERT INTO messages (conversation_id, role, text, reply_to, extra, created_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (conversation_id, role, text, reply_to,
         json.dumps(extra, ensure_ascii=False) if extra else None, at.isoformat()),
    ).lastrowid


def messages_today(user_id: int) -> int:
    """Questions this user asked in the last 24 hours."""
    with connect() as db:
        return db.execute(
            """SELECT COUNT(*) FROM messages m JOIN conversations c ON c.id = m.conversation_id
               WHERE c.user_id = ? AND m.role = 'user' AND m.created_at > ?""",
            (user_id, (now() - timedelta(days=1)).isoformat()),
        ).fetchone()[0]


def usage_for_question(message_id: int) -> dict:
    """Tokens and cost of one question, in total and by step."""
    with connect() as db:
        steps = [dict(row) for row in db.execute(
            """SELECT step, COUNT(*) AS calls, SUM(input_tokens) AS input_tokens,
                      SUM(output_tokens) AS output_tokens, SUM(cost_usd) AS cost_usd
               FROM usage WHERE message_id = ? GROUP BY step ORDER BY MIN(id)""",
            (message_id,))]
    total = {key: sum(s[key] for s in steps) for key in ("input_tokens", "output_tokens", "cost_usd")}
    return {**total, "steps": steps}


def log_unanswered(message_id: int) -> None:
    with connect() as db:
        db.execute("INSERT OR IGNORE INTO unanswered VALUES (?, ?)", (message_id, now().isoformat()))


def recent_messages(conversation_id: int, limit: int = 10) -> list[dict]:
    """Messages the agent may use as context: this conversation only."""
    with connect() as db:
        rows = db.execute(
            "SELECT role, text FROM messages WHERE conversation_id = ? ORDER BY id DESC LIMIT ?",
            (conversation_id, limit),
        ).fetchall()
    return [dict(row) for row in reversed(rows)]


def history(user_id: int, before_id: int | None = None, limit: int = 50) -> list[dict]:
    """The continuous chat shown on screen, oldest first, one page at a time."""
    with connect() as db:
        rows = db.execute(
            """SELECT m.id, m.conversation_id, m.role, m.text, m.reply_to, m.extra, m.created_at
               FROM messages m JOIN conversations c ON c.id = m.conversation_id
               WHERE c.user_id = ? AND (? IS NULL OR m.id < ?)
               ORDER BY m.id DESC LIMIT ?""",
            (user_id, before_id, before_id, limit),
        ).fetchall()
    return [
        {**dict(row), "extra": json.loads(row["extra"]) if row["extra"] else None}
        for row in reversed(rows)
    ]
