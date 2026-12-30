from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app import auth, config
from app.db import connect
from app.main import app

ASHA = {"username": "asha", "password": "password1"}


@pytest.fixture
def web():
    with TestClient(app, base_url="https://testserver") as client:
        yield client


def test_register_use_and_log_out(web):
    assert web.get("/api/messages").status_code == 401
    created = web.post("/api/register", json=ASHA)
    assert created.status_code == 201 and created.json()["is_admin"] is False
    cookie = created.headers["set-cookie"].lower()
    assert "httponly" in cookie and "secure" in cookie
    assert web.get("/api/messages").json() == []
    token = web.cookies["login"]
    web.post("/api/logout")
    assert auth.user_for_token(token) is None
    assert web.get("/api/me").status_code == 401


def test_health(web):
    assert web.get("/api/health").json() == {"status": "ok"}


def test_bad_credentials(web):
    web.post("/api/register", json=ASHA)
    assert web.post("/api/register", json={**ASHA, "username": "ASHA"}).status_code == 409
    assert web.post("/api/login", json={**ASHA, "password": "wrong-one"}).status_code == 401
    assert web.post("/api/login", json={**ASHA, "username": "nobody"}).status_code == 401
    assert web.post("/api/register", json={"username": "x y", "password": "1"}).status_code == 422


def test_admin_comes_from_settings(web):
    reply = web.post("/api/login", json={"username": "boss", "password": "boss-password"})
    assert reply.json()["is_admin"] is True


def test_expired_login_and_no_plain_secrets(web, monkeypatch):
    monkeypatch.setattr(config, "LOGIN_LIFETIME", timedelta(seconds=-1))
    auth.create_user("asha", "password1")
    token = auth.log_in("asha", "password1")
    assert auth.user_for_token(token) is None
    with connect() as db:
        stored = [str(tuple(r)) for t in ("users", "logins") for r in db.execute(f"SELECT * FROM {t}")]
    assert not any("password1" in row or token in row for row in stored)
