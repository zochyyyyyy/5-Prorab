"""Fetched pages of a source: text, links and HTTP validators of the last fetch."""

import sqlite3

from app.storage.db import dumps


def get(conn: sqlite3.Connection, source_id: str, url: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM documents WHERE source_id = ? AND url = ?", (source_id, url)
    ).fetchone()


def save(
    conn: sqlite3.Connection,
    source_id: str,
    *,
    url: str,
    title: str,
    text: str,
    content_hash: str,
    links: list[dict],
    relevant: bool,
    depth: int,
    week: int | None = None,
    section: str = "",
    etag: str | None,
    last_modified: str | None,
    fetched_at: str,
    checked_at: str,
) -> None:
    conn.execute(
        "INSERT INTO documents (source_id, url, title, text, content_hash, links, relevant, depth,"
        " week, section,"
        " etag, last_modified, fetched_at, checked_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
        " ON CONFLICT (source_id, url) DO UPDATE SET title = excluded.title, text = excluded.text,"
        " content_hash = excluded.content_hash, links = excluded.links,"
        " relevant = excluded.relevant, depth = excluded.depth, week = excluded.week,"
        " section = excluded.section, etag = excluded.etag,"
        " last_modified = excluded.last_modified, fetched_at = excluded.fetched_at,"
        " checked_at = excluded.checked_at",
        (
            source_id,
            url,
            title,
            text,
            content_hash,
            dumps(links),
            int(relevant),
            depth,
            week,
            section,
            etag,
            last_modified,
            fetched_at,
            checked_at,
        ),
    )


def relevant(conn: sqlite3.Connection, source_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM documents WHERE source_id = ? AND relevant = 1 ORDER BY depth, url",
        (source_id,),
    ).fetchall()


def forget_unvisited(conn: sqlite3.Connection, source_id: str, visited: set[str]) -> int:
    """After a complete crawl, pages that are no longer reachable stop counting as relevant."""
    found = conn.execute(
        "SELECT url FROM documents WHERE source_id = ? AND relevant = 1", (source_id,)
    ).fetchall()
    gone = [r["url"] for r in found if r["url"] not in visited]
    for url in gone:
        conn.execute(
            "UPDATE documents SET relevant = 0 WHERE source_id = ? AND url = ?", (source_id, url)
        )
    return len(gone)


def count(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
