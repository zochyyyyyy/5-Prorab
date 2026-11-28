import sqlite3

from app.storage.db import dumps, loads


def save(conn: sqlite3.Connection, result: dict) -> None:
    conn.execute(
        "INSERT INTO syncs (started_at, duration_ms, result) VALUES (?, ?, ?)",
        (result["started_at"], result["duration_ms"], dumps(result)),
    )


def last(conn: sqlite3.Connection) -> dict | None:
    row = conn.execute("SELECT result FROM syncs ORDER BY seq DESC LIMIT 1").fetchone()
    return loads(row["result"]) if row else None
