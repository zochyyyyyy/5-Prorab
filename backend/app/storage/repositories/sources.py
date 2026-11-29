import re
import sqlite3

from app.core import clock
from app.storage.db import loads, transaction


def to_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "type": row["type"],
        "name": row["name"],
        "real": bool(row["real"]),
        "url": row["url"],
        "status": row["status"],
        "last_synced_at": row["last_synced_at"],
        "error": row["error"],
    }


def rows(conn: sqlite3.Connection, ids: list[str] | None = None) -> list[sqlite3.Row]:
    found = conn.execute("SELECT * FROM sources ORDER BY created_at, id").fetchall()
    return [r for r in found if not ids or r["id"] in ids]


def list_all(conn: sqlite3.Connection) -> list[dict]:
    return [to_dict(r) for r in rows(conn)]


def get(conn: sqlite3.Connection, source_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
    return to_dict(row) if row else None


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:30] or "source"


def add(
    conn: sqlite3.Connection,
    type_: str,
    name: str,
    url: str,
    real: bool,
    course_code: str | None = None,
    source_id: str | None = None,
) -> dict:
    base = source_id or f"src_{_slug(course_code or name)}"
    with transaction(conn):
        existing = {r[0] for r in conn.execute("SELECT id FROM sources")}
        sid, n = base, 2
        while sid in existing:
            sid, n = f"{base}_{n}", n + 1
        conn.execute(
            "INSERT INTO sources (id, type, name, real, url, course_code, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (sid, type_, name, int(real), url, course_code, clock.iso(clock.now())),
        )
    return get(conn, sid)


def ensure_course_pages(conn: sqlite3.Connection, profile: dict, codes: list[str]) -> None:
    """One course_page source per configured course that has a public page."""
    courses = (profile.get("courses") or []) + (profile.get("extra_real_course_pages") or [])
    for course in courses:
        code, page = course.get("code"), course.get("page")
        if code not in codes or not page:
            continue
        sid = f"src_{_slug(code)}"
        if conn.execute("SELECT 1 FROM sources WHERE id = ?", (sid,)).fetchone():
            continue
        name = f"{code} – {course['name']}" if course.get("name") else code
        add(conn, "course_page", name, page, real=True, course_code=code, source_id=sid)


def ensure_portals(conn: sqlite3.Connection, public_url: str) -> None:
    """The simulated portals as sources (once; removing one is respected until a fresh DB)."""
    from app.scrapers.portals.simulator import SOURCES

    if conn.execute("SELECT 1 FROM settings WHERE key = 'portals_added'").fetchone():
        return
    for type_, (sid, name, path) in SOURCES.items():
        if not conn.execute("SELECT 1 FROM sources WHERE id = ?", (sid,)).fetchone():
            add(conn, type_, name, public_url.rstrip("/") + path, real=False, source_id=sid)
    conn.execute("INSERT INTO settings (key, value) VALUES ('portals_added', 'true')")


def delete(conn: sqlite3.Connection, source_id: str) -> bool:
    """Removes the source; tasks known only from it disappear with it."""
    now = clock.iso(clock.now())
    with transaction(conn):
        if not conn.execute("DELETE FROM sources WHERE id = ?", (source_id,)).rowcount:
            return False
        for row in conn.execute("SELECT id, source_ids FROM tasks WHERE removed_at IS NULL"):
            if loads(row["source_ids"], []) == [source_id]:
                conn.execute("UPDATE tasks SET removed_at = ? WHERE id = ?", (now, row["id"]))
    return True


def set_status(
    conn: sqlite3.Connection, source_id: str, status: str, error: str | None, synced_at: str | None
) -> None:
    conn.execute(
        "UPDATE sources SET status = ?, error = ?, last_synced_at = COALESCE(?, last_synced_at)"
        " WHERE id = ?",
        (status, error, synced_at, source_id),
    )
