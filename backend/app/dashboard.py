"""Numbers for the admin dashboard. It shows no chat text, except the questions
the Knowledge Base could not answer, and those come without a username."""
from datetime import timedelta

from . import chat_store, config
from .db import connect, now

INDIA = timedelta(hours=5, minutes=30)
CHART_DAYS = 30
MOODS = ("happy", "neutral", "not_happy")

# One row per question, with its label, feedback and cost.
QUESTIONS = """
    SELECT q.id, q.conversation_id, q.created_at, c.user_id,
           CASE WHEN q.text = :upload THEN 'resume_upload' ELSE COALESCE(l.question_type, 'not_labelled') END AS type,
           l.sentiment, f.rating, r.id IS NULL AS failed, u.message_id IS NOT NULL AS unanswered
    FROM messages q
    JOIN conversations c ON c.id = q.conversation_id
    LEFT JOIN messages r ON r.reply_to = q.id
    LEFT JOIN ai_labels l ON l.message_id = q.id
    LEFT JOIN human_feedback f ON f.message_id = r.id
    LEFT JOIN unanswered u ON u.message_id = q.id
    WHERE q.role = 'user' AND q.created_at >= :since"""


def read(days: int | None) -> dict:
    """Everything on the dashboard for the last few days, or all time if days is None."""
    since = (now() - timedelta(days=days)).isoformat() if days else ""
    values = {"since": since, "upload": chat_store.RESUME_UPLOAD}
    with connect() as db:
        def rows(sql: str, **more) -> list[dict]:
            return [dict(r) for r in db.execute(f"WITH questions AS ({QUESTIONS}) {sql}", values | more)]

        totals = rows("""
            SELECT (SELECT COUNT(*) FROM users) AS users,
                   (SELECT COUNT(DISTINCT user_id) FROM questions) AS active_users,
                   (SELECT COUNT(DISTINCT conversation_id) FROM questions) AS conversations,
                   (SELECT COUNT(*) FROM questions) AS questions,
                   (SELECT COUNT(*) FROM questions WHERE failed) AS failed,
                   COALESCE(SUM(input_tokens), 0) AS input_tokens, COALESCE(SUM(output_tokens), 0) AS output_tokens,
                   COALESCE(SUM(cost_usd), 0) AS cost_usd
            FROM usage WHERE created_at >= :since""")[0]
        steps = rows("""
            SELECT step, COUNT(*) AS calls, SUM(input_tokens) AS input_tokens, SUM(output_tokens) AS output_tokens,
                   SUM(cost_usd) AS cost_usd
            FROM usage WHERE created_at >= :since GROUP BY step ORDER BY cost_usd DESC""")
        users = rows("""
            SELECT u.username, COALESCE(q.conversations, 0) AS conversations, COALESCE(q.questions, 0) AS questions,
                   COALESCE(s.tokens, 0) AS tokens, COALESCE(s.cost_usd, 0) AS cost_usd, q.last_question_at
            FROM users u
            LEFT JOIN (SELECT user_id, COUNT(DISTINCT conversation_id) AS conversations, COUNT(*) AS questions,
                              MAX(created_at) AS last_question_at FROM questions GROUP BY user_id) q ON q.user_id = u.id
            LEFT JOIN (SELECT c.user_id, SUM(input_tokens + output_tokens) AS tokens, SUM(cost_usd) AS cost_usd
                       FROM usage JOIN conversations c ON c.id = usage.conversation_id
                       WHERE usage.created_at >= :since GROUP BY c.user_id) s ON s.user_id = u.id
            WHERE q.questions OR s.tokens ORDER BY cost_usd DESC, questions DESC LIMIT 100""")
        # Costs outside a conversation, such as preparing the Knowledge Base.
        system_cost = rows("""SELECT COALESCE(SUM(cost_usd), 0) AS cost FROM usage
                              WHERE conversation_id IS NULL AND created_at >= :since""")[0]["cost"]
        conversations = rows("""
            SELECT q.conversation_id AS id, u.username, MIN(q.created_at) AS started_at, COUNT(*) AS questions,
                   SUM(q.unanswered) AS unanswered,
                   (SELECT COALESCE(SUM(input_tokens + output_tokens), 0) FROM usage
                    WHERE usage.conversation_id = q.conversation_id) AS tokens,
                   (SELECT COALESCE(SUM(cost_usd), 0) FROM usage
                    WHERE usage.conversation_id = q.conversation_id) AS cost_usd
            FROM questions q JOIN users u ON u.id = q.user_id
            GROUP BY q.conversation_id ORDER BY started_at DESC LIMIT 50""")
        question_types = rows("SELECT type, COUNT(*) AS questions FROM questions GROUP BY type ORDER BY questions DESC")
        human = rows("SELECT rating AS mood, COUNT(*) AS n FROM questions WHERE rating IS NOT NULL GROUP BY rating")
        ai = rows("""SELECT sentiment AS mood, COUNT(*) AS n FROM questions
                     WHERE rating IS NULL AND sentiment IS NOT NULL GROUP BY sentiment""")
        unanswered = rows("""
            SELECT MAX(m.text) AS text, COUNT(*) AS times, MAX(q.created_at) AS last_asked_at
            FROM questions q JOIN messages m ON m.id = q.id WHERE q.unanswered
            GROUP BY LOWER(TRIM(m.text, ' ?.!')) ORDER BY times DESC, last_asked_at DESC LIMIT 50""")
        first_day = (now() + INDIA).date() - timedelta(days=min(days or CHART_DAYS, CHART_DAYS) - 1)
        per_day = {r["day"]: r for r in rows("""
            SELECT d.day, SUM(d.questions) AS questions, SUM(d.cost_usd) AS cost_usd FROM (
                SELECT date(created_at, '+330 minutes') AS day, 1 AS questions, 0 AS cost_usd FROM questions
                UNION ALL SELECT date(created_at, '+330 minutes'), 0, cost_usd FROM usage WHERE created_at >= :since) d
            WHERE d.day >= :first_day GROUP BY d.day""", first_day=first_day.isoformat())}
    days_shown = [(first_day + timedelta(days=i)).isoformat() for i in range(min(days or CHART_DAYS, CHART_DAYS))]
    return {
        "inr_per_usd": config.INR_PER_USD, "cost_today_usd": chat_store.cost_today(),
        "site_limit_usd": config.SITE_USD_PER_DAY, "totals": totals, "steps": steps, "users": users,
        "system_cost_usd": system_cost, "conversations": conversations, "question_types": question_types,
        "human_feedback": _moods(human), "ai_sentiment": _moods(ai), "unanswered": unanswered,
        "per_day": [per_day.get(day, {"day": day, "questions": 0, "cost_usd": 0}) for day in days_shown],
    }


def _moods(rows: list[dict]) -> dict[str, int]:
    counts = {r["mood"]: r["n"] for r in rows}
    return {mood: counts.get(mood, 0) for mood in MOODS}


def conversation(conversation_id: int) -> dict | None:
    """Cost of one conversation, by step and by question. No chat text."""
    with connect() as db:
        rows = [dict(r) for r in db.execute(
            f"SELECT * FROM ({QUESTIONS}) WHERE conversation_id = :id ORDER BY id",
            {"since": "", "upload": chat_store.RESUME_UPLOAD, "id": conversation_id})]
    if not rows:
        return None
    costs = chat_store.usage_by("message_id", [r["id"] for r in rows])
    return {
        "usage": chat_store.usage_by("conversation_id", [conversation_id]).get(conversation_id),
        "questions": [
            {"id": r["id"], "asked_at": r["created_at"], "type": r["type"], "failed": bool(r["failed"]),
             "unanswered": bool(r["unanswered"]), "human_feedback": r["rating"], "ai_sentiment": r["sentiment"],
             "usage": costs.get(r["id"])} for r in rows],
    }
