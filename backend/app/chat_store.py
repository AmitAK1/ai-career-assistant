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


def _usage(db, column: str, ids: list[int]) -> dict[int, dict]:
    """Tokens and cost by step, for each question or conversation id."""
    assert column in ("message_id", "conversation_id")
    result: dict[int, dict] = {}
    rows = db.execute(
        f"""SELECT {column} AS id, step, COUNT(*) AS calls, SUM(input_tokens) AS input_tokens,
                   SUM(output_tokens) AS output_tokens, SUM(cost_usd) AS cost_usd
            FROM usage WHERE {column} IN ({",".join("?" * len(ids))})
            GROUP BY {column}, step ORDER BY MIN(id)""", ids)
    for row in rows:
        step = dict(row)
        total = result.setdefault(step.pop("id"), {
            "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "cost_inr": 0.0, "steps": []})
        for key in ("input_tokens", "output_tokens", "cost_usd"):
            total[key] += step[key]
        total["cost_inr"] = total["cost_usd"] * config.INR_PER_USD
        total["steps"].append(step)
    return result


def usage_for_question(message_id: int) -> dict | None:
    with connect() as db:
        return _usage(db, "message_id", [message_id]).get(message_id)


def usage_for_conversation(user_id: int, conversation_id: int) -> dict | None:
    """None if this conversation does not belong to the user."""
    with connect() as db:
        if not db.execute("SELECT 1 FROM conversations WHERE id = ? AND user_id = ?",
                          (conversation_id, user_id)).fetchone():
            return None
        return _usage(db, "conversation_id", [conversation_id]).get(conversation_id, {
            "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "cost_inr": 0.0, "steps": []})


def shown_job_links(user_id: int) -> frozenset[str]:
    """Links of jobs this user has already seen."""
    with connect() as db:
        rows = db.execute(
            """SELECT m.extra FROM messages m JOIN conversations c ON c.id = m.conversation_id
               WHERE c.user_id = ? AND m.extra IS NOT NULL""", (user_id,)).fetchall()
    return frozenset(job["link"] for row in rows for job in json.loads(row["extra"]).get("jobs", []))


def log_unanswered(message_id: int) -> None:
    with connect() as db:
        db.execute("INSERT OR IGNORE INTO unanswered VALUES (?, ?)", (message_id, now().isoformat()))


def recent_messages(conversation_id: int, limit: int = 30) -> list[dict]:
    """Messages the agent sees word for word: this conversation only, without
    the ones already covered by the memory summary."""
    with connect() as db:
        rows = db.execute(
            """SELECT m.role, m.text FROM messages m
               JOIN conversations c ON c.id = m.conversation_id JOIN users u ON u.id = c.user_id
               WHERE c.id = ? AND m.id > u.memory_until ORDER BY m.id DESC LIMIT ?""",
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
        costs = _usage(db, "message_id", [r["reply_to"] for r in rows if r["reply_to"]])
    return [
        {**dict(row), "extra": json.loads(row["extra"]) if row["extra"] else None,
         "usage": costs.get(row["reply_to"])}
        for row in reversed(rows)
    ]
