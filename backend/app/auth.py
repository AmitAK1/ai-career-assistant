"""Accounts and logins. Passwords and login tokens are stored only as hashes."""
import hashlib
import hmac
import secrets
import sqlite3
from datetime import datetime

from . import config
from .db import connect, now


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}${_scrypt(password, salt).hex()}"


def check_password(password: str, stored: str) -> bool:
    salt, digest = stored.split("$")
    return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt)).hex(), digest)


# Checked when the username is unknown, so both failures take the same time.
_DUMMY_HASH = hash_password(secrets.token_hex(16))


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_user(username: str, password: str) -> int | None:
    """Return the new user's id, or None if the username is taken."""
    try:
        with connect() as db:
            return db.execute(
                "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
                (username, hash_password(password), now().isoformat()),
            ).lastrowid
    except sqlite3.IntegrityError:
        return None


def ensure_admin() -> None:
    """Create or update the admin account from environment variables."""
    if not (config.ADMIN_USERNAME and config.ADMIN_PASSWORD):
        return
    with connect() as db:
        db.execute(
            """INSERT INTO users (username, password_hash, is_admin, created_at)
               VALUES (?, ?, 1, ?)
               ON CONFLICT(username) DO UPDATE
               SET password_hash = excluded.password_hash, is_admin = 1""",
            (config.ADMIN_USERNAME, hash_password(config.ADMIN_PASSWORD), now().isoformat()),
        )


def log_in(username: str, password: str) -> str | None:
    """Return a login token, or None if the details are wrong."""
    with connect() as db:
        user = db.execute(
            "SELECT id, password_hash FROM users WHERE username = ?", (username,)
        ).fetchone()
        valid = check_password(password, user["password_hash"] if user else _DUMMY_HASH)
        if not (user and valid):
            return None
        token = secrets.token_urlsafe(32)
        db.execute(
            "INSERT INTO logins VALUES (?, ?, ?)",
            (_token_hash(token), user["id"], (now() + config.LOGIN_LIFETIME).isoformat()),
        )
        return token


def user_for_token(token: str) -> dict | None:
    with connect() as db:
        row = db.execute(
            """SELECT users.id, username, is_admin, expires_at
               FROM logins JOIN users ON users.id = user_id WHERE token_hash = ?""",
            (_token_hash(token),),
        ).fetchone()
    if not row or datetime.fromisoformat(row["expires_at"]) < now():
        return None
    return {"id": row["id"], "username": row["username"], "is_admin": bool(row["is_admin"])}


def log_out(token: str) -> None:
    with connect() as db:
        db.execute("DELETE FROM logins WHERE token_hash = ?", (_token_hash(token),))
