import sqlite3

from app.domain.reminders import default_settings
from app.storage.repositories import kv

KEY = "reminders"


def get(conn: sqlite3.Connection) -> dict:
    return kv.get(conn, KEY) or default_settings()


def put(conn: sqlite3.Connection, value: dict) -> dict:
    kv.put(conn, KEY, value)
    return value
