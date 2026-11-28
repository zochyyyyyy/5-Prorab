import sqlite3

from app.domain.reminders import default_settings
from app.storage.db import dumps, loads


def get(conn: sqlite3.Connection) -> dict:
    row = conn.execute("SELECT value FROM settings WHERE key = 'reminders'").fetchone()
    return loads(row["value"]) if row else default_settings()


def put(conn: sqlite3.Connection, value: dict) -> dict:
    conn.execute(
        "INSERT INTO settings (key, value) VALUES ('reminders', ?)"
        " ON CONFLICT (key) DO UPDATE SET value = excluded.value",
        (dumps(value),),
    )
    return value
