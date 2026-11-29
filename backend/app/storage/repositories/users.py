import sqlite3

from app.core import clock
from app.core.security import hash_password


def by_email(conn: sqlite3.Connection, email: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM users WHERE email = ?", (email.strip(),)).fetchone()


def by_id(conn: sqlite3.Connection, user_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def create(conn: sqlite3.Connection, email: str, password: str, is_admin: bool = False) -> int:
    cur = conn.execute(
        "INSERT INTO users (email, password_hash, is_admin, created_at) VALUES (?, ?, ?, ?)",
        (email.strip(), hash_password(password), int(is_admin), clock.iso(clock.now())),
    )
    return int(cur.lastrowid or 0)


def ensure_admin(conn: sqlite3.Connection, email: str, password: str) -> int:
    """The admin account from .env; its password follows .env on every start."""
    row = by_email(conn, email)
    if row is None:
        return create(conn, email, password, is_admin=True)
    conn.execute(
        "UPDATE users SET password_hash = ?, is_admin = 1 WHERE id = ?",
        (hash_password(password), row["id"]),
    )
    return int(row["id"])
