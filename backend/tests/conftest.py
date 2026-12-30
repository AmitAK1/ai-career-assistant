import pytest

from app import config, db, main


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    """Every test gets its own empty database and no real key."""
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setattr(config, "GEMINI_KEY", "")
    monkeypatch.setattr(config, "ADMIN_USERNAME", "boss")
    monkeypatch.setattr(config, "ADMIN_PASSWORD", "boss-password")
    db.init()
    main.failed_logins.clear()
    main.sign_ups.clear()
