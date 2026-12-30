import pytest
from fastapi.testclient import TestClient

from app import agent, chat_store, jobs, llm, matching, resume
from app.db import connect
from app.main import app
from test_resume import LINES, pdf

PROFILE = resume.Profile(is_resume=True, headline="Python developer", years_experience=2, skills=["Python"],
                         education=[], experience=[], job_searches=[])
JOB = {"title": "AI Engineer", "link": "https://alumnx.com/jobs/1"}
FILE = {"file": ("Asha_Resume.pdf", pdf(LINES), "application/pdf")}


@pytest.fixture
def web(monkeypatch):
    monkeypatch.setattr(resume, "build_profile", lambda *_: PROFILE)
    monkeypatch.setattr(matching, "find_jobs", lambda *_: [JOB])
    with TestClient(app, base_url="https://testserver") as client:
        client.post("/api/register", json={"username": "asha", "password": "password1"})
        yield client


def test_upload_saves_only_the_profile_and_can_be_deleted(web):
    reply = web.post("/api/resume", files=FILE).json()
    assert reply["extra"]["jobs"] == [JOB] and "Python developer" in reply["text"]
    assert web.get("/api/me").json()["has_resume"] is True
    with connect() as db:
        everything = str([tuple(r) for t in ("users", "messages") for r in db.execute(f"SELECT * FROM {t}")])
    assert "Example Corp" not in everything and "Asha_Resume" not in everything and "98765" not in everything
    assert web.delete("/api/resume").status_code == 204
    assert web.get("/api/me").json()["has_resume"] is False


def test_problems_are_explained(web, monkeypatch):
    assert web.post("/api/resume", files={"file": ("a.pdf", b"text")}).status_code == 422
    assert web.get("/api/messages").json() == []  # a bad file leaves nothing in the chat

    def fail(error):
        def run(*_):
            raise error
        return run
    monkeypatch.setattr(matching, "find_jobs", fail(jobs.JobsError("The portal is down.")))
    assert "The portal is down." in web.post("/api/resume", files=FILE).json()["text"]
    monkeypatch.setattr(resume, "build_profile", fail(llm.LLMError("busy")))
    assert web.post("/api/resume", files=FILE).status_code == 503
    web.post("/api/logout")
    assert web.post("/api/resume", files=FILE).status_code == 401


def test_agent_uses_the_saved_profile_and_skips_seen_jobs_for_more(web, monkeypatch):
    user = web.get("/api/me").json()["id"]
    turn = agent.Turn(llm.CallContext(), user)
    assert "upload" in agent._run("find_jobs_by_resume", {}, turn, True)["error"]
    web.post("/api/resume", files=FILE)
    calls = []
    monkeypatch.setattr(matching, "find_jobs", lambda *args: calls.append(args) or [JOB])
    result = agent._run("find_jobs_by_resume", {"more": True, "preference": "remote"}, turn, True)
    assert calls[0][0] == PROFILE and calls[0][2:] == ("remote", frozenset({JOB["link"]}))
    assert "link" not in result["jobs"][0] and turn.jobs == {JOB["link"]: JOB}
    assert chat_store.shown_job_links(user + 1) == frozenset()
