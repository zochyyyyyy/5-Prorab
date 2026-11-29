import sqlite3

from app.domain.reminders import default_settings
from app.storage.repositories import kv


def _key(user_id: int) -> str:
    return f"reminders:{user_id}"


def get(conn: sqlite3.Connection, user_id: int | None) -> dict:
    stored = kv.get(conn, _key(user_id)) if user_id is not None else None
    return stored or default_settings()


def put(conn: sqlite3.Connection, user_id: int, value: dict) -> dict:
    kv.put(conn, _key(user_id), value)
    return value
