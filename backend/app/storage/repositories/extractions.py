"""AI extraction result per page version; reused while the page text stays the same."""

import sqlite3

from app.core import clock
from app.storage.db import dumps


def get(conn: sqlite3.Connection, source_id: str, url: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM extractions WHERE source_id = ? AND url = ?", (source_id, url)
    ).fetchone()


def save(
    conn: sqlite3.Connection, source_id: str, url: str, content_hash: str, items: list[dict]
) -> None:
    conn.execute(
        "INSERT INTO extractions (source_id, url, content_hash, items, extracted_at)"
        " VALUES (?, ?, ?, ?, ?) ON CONFLICT (source_id, url) DO UPDATE SET"
        " content_hash = excluded.content_hash, items = excluded.items,"
        " extracted_at = excluded.extracted_at",
        (source_id, url, content_hash, dumps(items), clock.iso(clock.now())),
    )
