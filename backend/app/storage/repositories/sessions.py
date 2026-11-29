import sqlite3
from datetime import timedelta

from app.core import clock
from app.core.security import new_token


def create(conn: sqlite3.Connection, user_id: int, days: int) -> str:
    token = new_token()
    expires = clock.real_now() + timedelta(days=days)
    conn.execute(
        "INSERT INTO sessions (token, user_id, expires_at) VALUES (?, ?, ?)",
        (token, user_id, clock.iso(expires)),
    )
    return token


def user_id(conn: sqlite3.Connection, token: str) -> int | None:
    """Sessions expire in real time, so the demo time machine never logs anyone out."""
    row = conn.execute(
        "SELECT user_id, expires_at FROM sessions WHERE token = ?", (token,)
    ).fetchone()
    if row is None or clock.parse(row["expires_at"]) < clock.real_now():
        return None
    return int(row["user_id"])


def delete(conn: sqlite3.Connection, token: str) -> None:
    conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
