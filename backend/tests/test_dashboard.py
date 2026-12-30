from datetime import timedelta
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient

from app import agent, auth, chat_store, dashboard, labels, llm
from app.db import connect, now
from app.main import app


def ask(user, text="q", cost=0, rating=None, label=None, at=None, answered=True):
    conversation, question = chat_store.add_user_message(user, text, at)
    if cost:
        llm._log("agent_first_step", llm.config.TEXT_MODEL, llm.CallContext(conversation, question), 0,
                 input_tokens=cost, cached_tokens=0, output_tokens=0, is_estimate=False)
        if at:
            with connect() as db:
                db.execute("UPDATE usage SET created_at = ? WHERE message_id = ?", (at.isoformat(), question))
    if answered:
        reply = chat_store.add_reply(conversation, question, "answer", at=at)
        if rating:
            assert chat_store.set_feedback(user, reply, rating)
    if label:
        with connect() as db:
            db.execute("INSERT INTO ai_labels VALUES (?, ?, ?, '')", (question, *label))
    return conversation, question


def test_dashboard_numbers():
    asha, bala = auth.create_user("asha", "password1"), auth.create_user("bala", "password1")
    ask(bala, "old", cost=9000, rating="not_happy", at=now() - timedelta(days=20))
    ask(asha, "Fee?", cost=1000, rating="happy", label=("fees", "neutral"))
    _, hostel = ask(asha, "Hostel?", cost=3000, label=("other", "not_happy"))
    chat_store.log_unanswered(hostel)
    conversation, _ = ask(bala, chat_store.RESUME_UPLOAD, cost=2000)
    ask(bala, "lost", answered=False)
    llm._log("kb_index", llm.config.EMBEDDING_MODEL, llm.CallContext(), 0,
             input_tokens=1000, cached_tokens=0, output_tokens=0, is_estimate=True)

    data = dashboard.read(7)
    totals = data["totals"]
    assert (totals["active_users"], totals["questions"], totals["failed"]) == (2, 4, 1)
    assert data["human_feedback"] == {"happy": 1, "neutral": 0, "not_happy": 0}
    assert data["ai_sentiment"] == {"happy": 0, "neutral": 0, "not_happy": 1}  # only where nobody gave feedback
    assert {t["type"]: t["questions"] for t in data["question_types"]} == {
        "fees": 1, "other": 1, "resume_upload": 1, "not_labelled": 1}
    assert [u["username"] for u in data["users"]][0] == "asha"
    assert data["unanswered"][0]["text"] == "Hostel?" and "username" not in data["unanswered"][0]
    # Every rupee in the total is found again in each breakdown.
    for part in ([u["cost_usd"] for u in data["users"]] + [data["system_cost_usd"]],
                 [s["cost_usd"] for s in data["steps"]]):
        assert sum(part) == pytest.approx(totals["cost_usd"])
    assert dashboard.read(None)["human_feedback"]["not_happy"] == 1
    assert len(data["per_day"]) == 7 and sum(d["questions"] for d in dashboard.read(30)["per_day"]) == 5

    details = dashboard.conversation(conversation)
    assert [q["type"] for q in details["questions"]] == ["resume_upload", "not_labelled"]
    assert "text" not in details["questions"][0]


def test_empty_dashboard():
    assert dashboard.read(30)["totals"]["cost_usd"] == 0


def test_feedback_only_on_own_replies(monkeypatch):
    monkeypatch.setattr(agent, "answer", lambda *_: agent.Reply("Hello"))
    monkeypatch.setattr(labels, "label_new_questions", lambda: None)
    with TestClient(app, base_url="https://testserver") as web:
        web.post("/api/register", json={"username": "asha", "password": "password1"})
        reply = web.post("/api/messages", json={"text": "hi"}).json()
        path = f"/api/messages/{reply['id']}/feedback"

        def saved():
            return web.get("/api/messages").json()[-1]["feedback"]
        for rating in ("happy", "not_happy", None):
            assert web.put(path, json={"rating": rating}).status_code == 204
            assert saved() == rating
        assert web.put(path, json={"rating": "angry"}).status_code == 422
        assert web.put(f"/api/messages/{reply['reply_to']}/feedback", json={"rating": "happy"}).status_code == 404
        web.post("/api/register", json={"username": "bala", "password": "password1"})
        assert web.put(path, json={"rating": "happy"}).status_code == 404


def test_labels_answered_questions_once_and_retries_later(monkeypatch):
    user = auth.create_user("asha", "password1")
    ask(user, "Fee?")
    ask(user, chat_store.RESUME_UPLOAD)
    ask(user, "That did not help")
    ask(user, "failed", answered=False)
    prompts = []

    def generate(step, prompt, *_):
        prompts.append(prompt)
        if len(prompts) == 2:
            raise llm.LLMError("busy")
        return NS(text='{"question_type": "fees", "sentiment": "not_happy"}')
    monkeypatch.setattr(llm, "generate", generate)
    labels.label_new_questions()
    labels.label_new_questions()
    labels.label_new_questions()
    assert len(prompts) == 3
    assert prompts[0].endswith("That did not help") and "Fee?" in prompts[0]  # earlier messages are the context
    with connect() as db:
        assert db.execute("SELECT COUNT(*) FROM ai_labels").fetchone()[0] == 2
        assert db.execute("SELECT COUNT(*) FROM human_feedback").fetchone()[0] == 0
