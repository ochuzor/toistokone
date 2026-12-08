from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
import string
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..sqlite import open_connection


SESSION_DAYS = 30
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE, password_hash TEXT NOT NULL, created_at TEXT NOT NULL, is_admin INTEGER NOT NULL DEFAULT 0, is_active INTEGER NOT NULL DEFAULT 1, must_change_password INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires_at TEXT NOT NULL);
"""

@dataclass(frozen=True)
class User:
    id: int
    username: str
    is_admin: bool = False
    is_active: bool = True
    must_change_password: bool = False

def _now() -> datetime: return datetime.now(timezone.utc)
def _hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}${digest.hex()}"
def _verify(password: str, stored: str) -> bool:
    salt_hex, digest_hex = stored.split("$", 1)
    return hmac.compare_digest(_hash_password(password, bytes.fromhex(salt_hex)).split("$", 1)[1], digest_hex)
def initialize(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open_connection(path) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA busy_timeout=5000")
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(SCHEMA)
        columns = {column[1] for column in db.execute("PRAGMA table_info(users)")}
        for name, definition in (("is_admin", "INTEGER NOT NULL DEFAULT 0"), ("is_active", "INTEGER NOT NULL DEFAULT 1"), ("must_change_password", "INTEGER NOT NULL DEFAULT 0")):
            if name not in columns:
                db.execute(f"ALTER TABLE users ADD COLUMN {name} {definition}")


def configure_admin(path: Path, username: str | None) -> None:
    """Make the configured active username the sole administrator for this startup."""
    with open_connection(path) as db:
        db.execute("UPDATE users SET is_admin = 0")
        if username is None:
            return
        row = db.execute("SELECT id FROM users WHERE username = ? AND is_active = 1", (username,)).fetchone()
        if row is None:
            raise ValueError("ADMIN_USERNAME must name an active existing account.")
        db.execute("UPDATE users SET is_admin = 1 WHERE id = ?", (row[0],))


def create_user(path: Path, username: str, password: str, *, is_admin: bool | None = None, must_change_password: bool = False) -> User:
    if not username.replace("_", "").replace("-", "").isalnum() or not 2 <= len(username) <= 48: raise ValueError("Username must be 2–48 letters, numbers, hyphens, or underscores.")
    if len(password) < 10: raise ValueError("Password must be at least 10 characters.")
    with open_connection(path) as db:
        if is_admin is None:
            is_admin = False
        try: user_id = db.execute("INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)", (username, _hash_password(password), _now().isoformat())).lastrowid
        except sqlite3.IntegrityError as error: raise ValueError("Username already exists.") from error
        db.execute("UPDATE users SET is_admin = ?, must_change_password = ? WHERE id = ?", (int(is_admin), int(must_change_password), user_id))
    return User(user_id, username, bool(is_admin), True, must_change_password)
def reset_password(path: Path, username: str, password: str) -> None:
    if len(password) < 10: raise ValueError("Password must be at least 10 characters.")
    with open_connection(path) as db:
        if not db.execute("UPDATE users SET password_hash = ?, must_change_password = 0 WHERE username = ?", (_hash_password(password), username)).rowcount: raise LookupError("User does not exist.")
        db.execute("DELETE FROM sessions WHERE user_id = (SELECT id FROM users WHERE username = ?)", (username,))


def _user_from_row(row: tuple[object, ...]) -> User:
    return User(int(row[0]), str(row[1]), bool(row[2]), bool(row[3]), bool(row[4]))


def authenticate(path: Path, username: str, password: str) -> User | None:
    with open_connection(path) as db: row = db.execute("SELECT id, username, password_hash, is_admin, is_active, must_change_password FROM users WHERE username = ?", (username,)).fetchone()
    return _user_from_row((row[0], row[1], row[3], row[4], row[5])) if row and bool(row[4]) and _verify(password, row[2]) else None
def create_session(path: Path, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    with open_connection(path) as db: db.execute("INSERT INTO sessions VALUES (?, ?, ?)", (hashlib.sha256(token.encode()).hexdigest(), user_id, (_now() + timedelta(days=SESSION_DAYS)).isoformat()))
    return token
def user_for_session(path: Path, token: str | None) -> User | None:
    if not token: return None
    with open_connection(path) as db:
        row = db.execute("SELECT users.id, users.username, users.is_admin, users.is_active, users.must_change_password FROM sessions JOIN users ON users.id = sessions.user_id WHERE sessions.token_hash = ? AND sessions.expires_at > ? AND users.is_active = 1", (hashlib.sha256(token.encode()).hexdigest(), _now().isoformat())).fetchone()
    return _user_from_row(row) if row else None
def revoke_session(path: Path, token: str | None) -> None:
    if token:
        with open_connection(path) as db: db.execute("DELETE FROM sessions WHERE token_hash = ?", (hashlib.sha256(token.encode()).hexdigest(),))


def list_users(path: Path) -> list[User]:
    with open_connection(path) as db:
        rows = db.execute("SELECT id, username, is_admin, is_active, must_change_password FROM users ORDER BY username COLLATE NOCASE").fetchall()
    return [_user_from_row(row) for row in rows]


def temporary_password() -> str:
    alphabet = string.ascii_letters + string.digits
    return "TK-" + "".join(secrets.choice(alphabet) for _ in range(18))


def create_temporary_user(path: Path, username: str) -> tuple[User, str]:
    password = temporary_password()
    return create_user(path, username, password, is_admin=False, must_change_password=True), password


def reset_temporary_password(path: Path, user_id: int) -> str:
    password = temporary_password()
    with open_connection(path) as db:
        if not db.execute("UPDATE users SET password_hash = ?, must_change_password = 1 WHERE id = ? AND is_active = 1", (_hash_password(password), user_id)).rowcount:
            raise LookupError("Active user does not exist.")
        db.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    return password


def deactivate_user(path: Path, user_id: int) -> bool:
    with open_connection(path) as db:
        changed = db.execute("UPDATE users SET is_active = 0 WHERE id = ? AND is_active = 1", (user_id,)).rowcount
        if changed:
            db.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    return bool(changed)


def change_password(path: Path, user_id: int, current_password: str, new_password: str) -> None:
    if len(new_password) < 10:
        raise ValueError("Password must be at least 10 characters.")
    with open_connection(path) as db:
        row = db.execute("SELECT password_hash FROM users WHERE id = ? AND is_active = 1", (user_id,)).fetchone()
        if row is None or not _verify(current_password, row[0]):
            raise ValueError("Current password is incorrect.")
        db.execute("UPDATE users SET password_hash = ?, must_change_password = 0 WHERE id = ?", (_hash_password(new_password), user_id))
