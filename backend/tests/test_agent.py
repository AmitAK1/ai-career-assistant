import pytest
from fastapi.testclient import TestClient
from google.genai import types

from app import agent, auth, chat_store, config, jobs, knowledge, llm
from app.db import connect
from app.main import app

SECTIONS = [{"id": 8, "source": "3. Programs", "text": "Fee ₹20,060"},
            {"id": 19, "source": "The two plans", "text": "₹25,000"}]
JOB = {"title": "AI Engineer", "link": "https://alumnx.com/jobs/1", "mode": "remote"}


def tool(name, **args):
    return name, args


@pytest.fixture
def ask(monkeypatch):
    """Run the agent with scripted model turns. Each turn is a list of tool calls."""
    limits, sent = [], []

    def search(query, limit, context):
        limits.append(limit)
        return SECTIONS

    monkeypatch.setattr(knowledge, "search", search)
    monkeypatch.setattr(jobs, "by_keyword", lambda keyword: [JOB])

    def run(*turns):
        queue = list(turns)

        def generate(step, contents, settings, context):
            sent.append(list(contents))
            parts = [types.Part(function_call=types.FunctionCall(id=f"c{i}", name=n, args=a))
                     for i, (n, a) in enumerate(queue.pop(0))]
            return types.GenerateContentResponse(candidates=[
                types.Candidate(content=types.Content(role="model", parts=parts))])

        monkeypatch.setattr(llm, "generate", generate)
        user = auth.create_user("asha", "password1")
        run.question = chat_store.add_user_message(user, "What is the fee?")
        reply = agent.answer(user, *run.question)
        assert not queue, "the agent stopped early"
        return reply

    run.limits, run.sent = limits, sent
    return run


def unanswered():
    with connect() as db:
        return db.execute("SELECT COUNT(*) FROM unanswered").fetchone()[0]


SEARCH = [tool("search_knowledge_base", query="fee")]
NOT_THERE = [tool("send_reply", kind="not_available", text="made-up words")]


def test_sources_come_from_retrieved_sections_only(ask):
    reply = ask(SEARCH, [tool("send_reply", kind="knowledge", text="₹20,060", section_ids=[8, 999, 8])])
    assert (reply.text, reply.sources) == ("₹20,060", ["3. Programs"])
    assert ask.limits == [5] and unanswered() == 0


def test_not_available_needs_a_second_wider_search(ask):
    reply = ask(SEARCH, NOT_THERE, SEARCH, NOT_THERE)
    assert reply.text == agent.NOT_AVAILABLE
    assert ask.limits == [5, 10] and unanswered() == 1


def test_an_answer_without_real_sources_is_not_shown(ask):
    invented = [tool("send_reply", kind="knowledge", text="It is free!", section_ids=[999])]
    reply = ask(SEARCH, invented, invented)
    assert reply.text == agent.NOT_AVAILABLE and unanswered() == 1


def test_jobs_keep_portal_links_and_the_model_never_sees_them(ask):
    reply = ask([tool("find_jobs_by_keyword", keyword="AI")],
                [tool("send_reply", kind="jobs", text="Here is one:")])
    assert reply.jobs == [JOB]
    assert JOB["link"] not in str(ask.sent[-1])


def test_reply_sent_together_with_a_search_is_held_back(ask):
    done = tool("send_reply", kind="knowledge", text="ok", section_ids=[8])
    assert ask(SEARCH + [done], [done]).text == "ok"


def test_failed_questions_are_not_answered_later():
    chat = [("user", "failed 1"), ("user", "failed 2"), ("user", "a"), ("assistant", "b"), ("user", "now")]
    kept = agent._without_failed_questions([{"role": r, "text": t} for r, t in chat])
    assert [m["text"] for m in kept] == ["a", "b", "now"]


def test_it_stops_after_the_step_limit(ask):
    with pytest.raises(llm.LLMError):
        ask(*[SEARCH] * agent.MAX_STEPS)


def test_chat_endpoint_saves_replies_and_enforces_the_daily_limit(monkeypatch):
    monkeypatch.setattr(config, "MESSAGES_PER_USER_PER_DAY", 2)
    monkeypatch.setattr(agent, "answer", lambda *_: agent.Reply("Hello", ["3. Programs"]))
    with TestClient(app, base_url="https://testserver") as web:
        assert web.post("/api/messages", json={"text": "hi"}).status_code == 401
        web.post("/api/register", json={"username": "asha", "password": "password1"})
        assert web.post("/api/messages", json={"text": "  "}).status_code == 422
        sent = web.post("/api/messages", json={"text": "hi"}).json()
        saved = web.get("/api/messages").json()
        assert [m["text"] for m in saved] == ["hi", "Hello"]
        assert saved[1]["extra"]["sources"] == ["3. Programs"] and sent["id"] == saved[1]["id"]

        def busy(*_):
            raise llm.LLMError("The assistant is busy.")
        monkeypatch.setattr(agent, "answer", busy)
        assert web.post("/api/messages", json={"text": "hi"}).status_code == 503
        assert web.post("/api/messages", json={"text": "hi"}).status_code == 429
