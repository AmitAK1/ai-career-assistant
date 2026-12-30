import pytest
from fastapi.testclient import TestClient

from app import agent, auth, chat_store, llm
from app.main import app


def log(step, conversation, message, tokens):
    llm._log(step, "gemini-3.1-flash-lite", llm.CallContext(conversation, message), 0,
             input_tokens=tokens, cached_tokens=0, output_tokens=0, is_estimate=False)


def test_cost_by_step_question_and_conversation():
    user = auth.create_user("asha", "password1")
    conversation, first = chat_store.add_user_message(user, "a")
    log("agent_first_step", conversation, first, 100)
    log("agent_next_step", conversation, first, 200)
    log("agent_next_step", conversation, first, 300)
    chat_store.add_reply(conversation, first, "b")
    _, second = chat_store.add_user_message(user, "c")
    log("agent_first_step", conversation, second, 1000)
    log("memory", conversation, None, 5000)

    question = chat_store.usage_for_question(first)
    assert question["input_tokens"] == 600
    assert [(s["step"], s["calls"], s["input_tokens"]) for s in question["steps"]] == [
        ("agent_first_step", 1, 100), ("agent_next_step", 2, 500)]
    assert chat_store.usage_for_conversation(user, conversation)["input_tokens"] == 6600
    assert [m["usage"] and m["usage"]["input_tokens"] for m in chat_store.history(user)] == [None, 600, None]
    assert question["cost_usd"] == pytest.approx(600 * 0.25 / 1e6)


def test_users_cannot_read_each_others_costs(monkeypatch):
    monkeypatch.setattr(agent, "answer", lambda *_: agent.Reply("Hello"))
    with TestClient(app, base_url="https://testserver") as web:
        web.post("/api/register", json={"username": "asha", "password": "password1"})
        conversation = web.post("/api/messages", json={"text": "hi"}).json()["conversation_id"]
        path = f"/api/conversations/{conversation}/usage"
        assert web.get(path).status_code == 200
        web.post("/api/register", json={"username": "bala", "password": "password1"})
        assert web.get(path).status_code == 404
        web.post("/api/logout")
        assert web.get(path).status_code == 401
