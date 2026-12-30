import pytest
from fastapi.testclient import TestClient

from app import agent, config, labels, llm
from app.main import app
from app.throttle import Throttle


@pytest.fixture
def web(monkeypatch):
    monkeypatch.setattr(agent, "answer", lambda *_: agent.Reply("Hello"))
    monkeypatch.setattr(labels, "label_new_questions", lambda: None)
    with TestClient(app, base_url="https://testserver") as client:
        yield client


def enter(web, path, name, password="password1", address="1.1.1.1"):
    return web.post(f"/api/{path}", json={"username": name, "password": password},
                    headers={"x-forwarded-for": address}).status_code


def test_site_limit_stops_everyone_but_admins(web, monkeypatch):
    enter(web, "register", "asha")
    assert web.post("/api/messages", json={"text": "hi"}).status_code == 200
    llm._log("a", config.TEXT_MODEL, llm.CallContext(), 0, input_tokens=400_000, cached_tokens=0,
             output_tokens=0, is_estimate=False)  # $0.10
    stopped = web.post("/api/messages", json={"text": "hi"})
    assert stopped.status_code == 429 and "all users" in stopped.json()["detail"]
    assert web.post("/api/resume", files={"file": ("a.pdf", b"x")}).status_code == 429
    assert len(web.get("/api/messages").json()) == 2  # old chat stays readable, nothing new was saved
    enter(web, "login", "boss", "boss-password")
    assert web.post("/api/messages", json={"text": "hi"}).status_code == 200


def test_password_guessing_is_blocked_per_address(web):
    for _ in range(config.FAILED_LOGINS_PER_15_MIN):
        assert enter(web, "login", "boss", "wrong-password") == 401
    assert enter(web, "login", "boss", "boss-password") == 429
    assert enter(web, "login", "boss", "boss-password", address="2.2.2.2") == 200
    # A made-up first entry in the header does not help: Caddy's own entry is the last one.
    assert enter(web, "login", "boss", "boss-password", address="9.9.9.9, 1.1.1.1") == 429


def test_mass_sign_up_is_blocked(web):
    codes = [enter(web, "register", f"user{i}") for i in range(config.SIGN_UPS_PER_HOUR + 1)]
    assert codes == [201] * config.SIGN_UPS_PER_HOUR + [429]


def test_throttle_forgets_after_the_window():
    clock = [0.0]
    throttle = Throttle(1, 60, lambda: clock[0])
    throttle.add("a")
    assert throttle.is_blocked("a") and not throttle.is_blocked("b")
    clock[0] = 60
    assert not throttle.is_blocked("a") and not throttle.events
