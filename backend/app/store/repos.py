"""Data access shared by the API and the sync pipeline. Data sets are small (one student), so
filtering and sorting happen in Python on top of plain SQL."""

import re
import sqlite3
from datetime import datetime

from app import clock
from app.domain.reminders import default_settings, reminder_times
from app.store.db import dumps, loads, transaction

TASK_DEFAULTS: dict = {
    "course_code": "",
    "course_name": "",
    "kind": "other",
    "title": "",
    "description": "",
    "deadline": None,
    "deadline_raw": "",
    "deadline_resolved_by": "none",
    "deliverable": "",
    "submit_where": "",
    "points_max": None,
    "submission_status": "unknown",
    "confidence": 0.5,
    "flags": [],
    "conflict": None,
    "evidence": [],
}
CHANGED_KINDS = {"deadline_changed", "updated"}


# ---------------------------------------------------------------- sources


def _source(row: sqlite3.Row) -> dict:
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


def list_sources(conn: sqlite3.Connection) -> list[dict]:
    return [_source(r) for r in conn.execute("SELECT * FROM sources ORDER BY created_at, id")]


def source_rows(conn: sqlite3.Connection, ids: list[str] | None = None) -> list[sqlite3.Row]:
    rows = conn.execute("SELECT * FROM sources ORDER BY created_at, id").fetchall()
    return [r for r in rows if not ids or r["id"] in ids]


def get_source(conn: sqlite3.Connection, source_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
    return _source(row) if row else None


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:30] or "source"


def add_source(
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
    return get_source(conn, sid)


def ensure_course_sources(conn: sqlite3.Connection, profile: dict, codes: list[str]) -> None:
    """Create one course_page source per configured course that has a public page."""
    courses = (profile.get("courses") or []) + (profile.get("extra_real_course_pages") or [])
    for course in courses:
        code, page = course.get("code"), course.get("page")
        if code not in codes or not page:
            continue
        sid = f"src_{_slug(code)}"
        if conn.execute("SELECT 1 FROM sources WHERE id = ?", (sid,)).fetchone():
            continue
        name = f"{code} – {course['name']}" if course.get("name") else code
        add_source(conn, "course_page", name, page, real=True, course_code=code, source_id=sid)


def delete_source(conn: sqlite3.Connection, source_id: str) -> bool:
    now = clock.iso(clock.now())
    with transaction(conn):
        if not conn.execute("DELETE FROM sources WHERE id = ?", (source_id,)).rowcount:
            return False
        for row in conn.execute("SELECT id, source_ids FROM tasks WHERE removed_at IS NULL"):
            if loads(row["source_ids"], []) == [source_id]:
                conn.execute("UPDATE tasks SET removed_at = ? WHERE id = ?", (now, row["id"]))
    return True


def set_source_status(
    conn: sqlite3.Connection, source_id: str, status: str, error: str | None, synced_at: str | None
) -> None:
    conn.execute(
        "UPDATE sources SET status = ?, error = ?, last_synced_at = COALESCE(?, last_synced_at)"
        " WHERE id = ?",
        (status, error, synced_at, source_id),
    )


# ---------------------------------------------------------------- documents


def get_document(conn: sqlite3.Connection, source_id: str, url: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM documents WHERE source_id = ? AND url = ?", (source_id, url)
    ).fetchone()


def save_document(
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
    etag: str | None,
    last_modified: str | None,
    fetched_at: str,
    checked_at: str,
) -> None:
    conn.execute(
        "INSERT INTO documents (source_id, url, title, text, content_hash, links, relevant, depth,"
        " etag, last_modified, fetched_at, checked_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
        " ON CONFLICT (source_id, url) DO UPDATE SET title = excluded.title, text = excluded.text,"
        " content_hash = excluded.content_hash, links = excluded.links,"
        " relevant = excluded.relevant, depth = excluded.depth, etag = excluded.etag,"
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
            etag,
            last_modified,
            fetched_at,
            checked_at,
        ),
    )


def relevant_documents(conn: sqlite3.Connection, source_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM documents WHERE source_id = ? AND relevant = 1 ORDER BY depth, url",
        (source_id,),
    ).fetchall()


def forget_unvisited(conn: sqlite3.Connection, source_id: str, visited: set[str]) -> int:
    """After a complete crawl, pages that are no longer reachable stop counting as relevant."""
    rows = conn.execute(
        "SELECT url FROM documents WHERE source_id = ? AND relevant = 1", (source_id,)
    ).fetchall()
    gone = [r["url"] for r in rows if r["url"] not in visited]
    for url in gone:
        conn.execute(
            "UPDATE documents SET relevant = 0 WHERE source_id = ? AND url = ?", (source_id, url)
        )
    return len(gone)


# ---------------------------------------------------------------- extractions


def get_extraction(conn: sqlite3.Connection, source_id: str, url: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM extractions WHERE source_id = ? AND url = ?", (source_id, url)
    ).fetchone()


def save_extraction(
    conn: sqlite3.Connection, source_id: str, url: str, content_hash: str, items: list[dict]
) -> None:
    conn.execute(
        "INSERT INTO extractions (source_id, url, content_hash, items, extracted_at)"
        " VALUES (?, ?, ?, ?, ?) ON CONFLICT (source_id, url) DO UPDATE SET"
        " content_hash = excluded.content_hash, items = excluded.items,"
        " extracted_at = excluded.extracted_at",
        (source_id, url, content_hash, dumps(items), clock.iso(clock.now())),
    )


# ---------------------------------------------------------------- settings


def get_reminder_settings(conn: sqlite3.Connection) -> dict:
    row = conn.execute("SELECT value FROM settings WHERE key = 'reminders'").fetchone()
    return loads(row["value"]) if row else default_settings()


def put_reminder_settings(conn: sqlite3.Connection, value: dict) -> dict:
    conn.execute(
        "INSERT INTO settings (key, value) VALUES ('reminders', ?)"
        " ON CONFLICT (key) DO UPDATE SET value = excluded.value",
        (dumps(value),),
    )
    return value


# ---------------------------------------------------------------- changes


def _change(row: sqlite3.Row) -> dict:
    return {
        "id": f"chg_{row['seq']}",
        "task_id": row["task_id"],
        "course_code": row["course_code"],
        "kind": row["kind"],
        "field": row["field"],
        "old_value": row["old_value"],
        "new_value": row["new_value"],
        "source_id": row["source_id"],
        "detected_at": row["detected_at"],
        "seen": bool(row["seen"]),
    }


def add_change(conn: sqlite3.Connection, change: dict) -> None:
    conn.execute(
        "INSERT INTO changes (task_id, course_code, kind, field, old_value, new_value,"
        " source_id, detected_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            change["task_id"],
            change.get("course_code") or "",
            change["kind"],
            change.get("field") or "",
            change.get("old_value"),
            change.get("new_value"),
            change.get("source_id") or "",
            change["detected_at"],
        ),
    )


def list_changes(
    conn: sqlite3.Connection, since: datetime | None = None, unseen: bool | None = None
) -> list[dict]:
    rows = conn.execute("SELECT * FROM changes ORDER BY seq DESC").fetchall()
    out = []
    for row in rows:
        if unseen is True and row["seen"]:
            continue
        if unseen is False and not row["seen"]:
            continue
        if since and clock.parse(row["detected_at"]) < since:
            continue
        out.append(_change(row))
    return out


def mark_seen(conn: sqlite3.Connection, ids: list[str]) -> None:
    seqs = [int(i[4:]) for i in ids if re.fullmatch(r"chg_\d+", i)]
    if seqs:
        marks = ",".join("?" * len(seqs))
        conn.execute(f"UPDATE changes SET seen = 1 WHERE seq IN ({marks})", seqs)


def unseen_kinds(conn: sqlite3.Connection) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for row in conn.execute("SELECT task_id, kind FROM changes WHERE seen = 0"):
        out.setdefault(row["task_id"], set()).add(row["kind"])
    return out


# ---------------------------------------------------------------- tasks


def task_rows(conn: sqlite3.Connection, include_removed: bool = False) -> list[sqlite3.Row]:
    sql = "SELECT * FROM tasks" + ("" if include_removed else " WHERE removed_at IS NULL")
    return conn.execute(sql).fetchall()


def task_row(conn: sqlite3.Connection, task_id: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM tasks WHERE id = ? AND removed_at IS NULL", (task_id,)
    ).fetchone()


def present_task(
    row: sqlite3.Row, unseen: set[str], reminder_settings: dict, now: datetime
) -> dict:
    """Stored task (derived from sources) + the student's own decisions -> contract Task."""
    data = {**TASK_DEFAULTS, **loads(row["data"], {})}
    overrides: dict = loads(row["overrides"], {})
    resolution: dict | None = loads(row["resolution"])
    flags = set(data["flags"])
    conflict = data["conflict"]

    if conflict and resolution and resolution.get("values") == conflict["values"]:
        data["deadline"] = resolution["value"]
        data["deadline_resolved_by"] = "user"
        conflict = None
        flags.discard("conflict")
    if "deadline" in overrides:  # the student's own date also settles any conflict
        data["deadline"] = overrides["deadline"]
        data["deadline_resolved_by"] = "user"
        conflict = None
        flags.discard("conflict")
    for key in ("title", "submit_where"):
        if key in overrides:
            data[key] = overrides[key]

    lead = (["new"] if "created" in unseen else []) + (
        ["changed"] if unseen & CHANGED_KINDS else []
    )
    data["flags"] = lead + [f for f in ("conflict", "uncertain") if f in flags]
    data["conflict"] = conflict
    data["status"] = row["status"]
    data["id"] = row["id"]
    data["updated_at"] = row["updated_at"]

    reminders: list[str] = []
    if data["deadline"] and row["status"] != "dismissed":
        times = reminder_times(
            clock.parse(data["deadline"]), data["kind"], data["course_code"], reminder_settings, now
        )
        reminders = [clock.iso(t) for t in times]
    data["reminders"] = reminders
    return data


def list_tasks(conn: sqlite3.Connection, now: datetime | None = None) -> list[dict]:
    now = now or clock.now()
    unseen = unseen_kinds(conn)
    settings = get_reminder_settings(conn)
    return [present_task(r, unseen.get(r["id"], set()), settings, now) for r in task_rows(conn)]


def get_task(conn: sqlite3.Connection, task_id: str, now: datetime | None = None) -> dict | None:
    row = task_row(conn, task_id)
    if row is None:
        return None
    unseen = unseen_kinds(conn).get(task_id, set())
    return present_task(row, unseen, get_reminder_settings(conn), now or clock.now())


def insert_task(
    conn: sqlite3.Connection,
    task_id: str,
    identity: str,
    data: dict,
    source_ids: list[str],
    now: str,
) -> None:
    conn.execute(
        "INSERT INTO tasks (id, identity, source_ids, data, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (task_id, identity, dumps(source_ids), dumps(data), now, now),
    )


def update_task_from_sources(
    conn: sqlite3.Connection, task_id: str, data: dict, source_ids: list[str], now: str | None
) -> None:
    """New source data for a task; `now` is None when nothing visible changed."""
    sql = "UPDATE tasks SET data = ?, source_ids = ?, missing_syncs = 0, removed_at = NULL"
    args: list = [dumps(data), dumps(source_ids)]
    if now is not None:
        sql += ", updated_at = ?"
        args.append(now)
    conn.execute(sql + " WHERE id = ?", [*args, task_id])


def mark_task_missing(conn: sqlite3.Connection, task_id: str, missing: int, removed_at: str | None):
    conn.execute(
        "UPDATE tasks SET missing_syncs = ?, removed_at = ? WHERE id = ?",
        (missing, removed_at, task_id),
    )


def update_task_user_state(
    conn: sqlite3.Connection,
    task_id: str,
    *,
    status: str | None = None,
    overrides: dict | None = None,
    resolution: dict | None = None,
    clear_resolution: bool = False,
) -> None:
    sets, args = ["updated_at = ?"], [clock.iso(clock.now())]
    if status is not None:
        sets.append("status = ?")
        args.append(status)
    if overrides is not None:
        sets.append("overrides = ?")
        args.append(dumps(overrides))
    if resolution is not None or clear_resolution:
        sets.append("resolution = ?")
        args.append(dumps(resolution) if resolution is not None else None)
    conn.execute(f"UPDATE tasks SET {', '.join(sets)} WHERE id = ?", [*args, task_id])


# ---------------------------------------------------------------- syncs


def save_sync(conn: sqlite3.Connection, result: dict) -> None:
    conn.execute(
        "INSERT INTO syncs (started_at, duration_ms, result) VALUES (?, ?, ?)",
        (result["started_at"], result["duration_ms"], dumps(result)),
    )


def last_sync(conn: sqlite3.Connection) -> dict | None:
    row = conn.execute("SELECT result FROM syncs ORDER BY seq DESC LIMIT 1").fetchone()
    return loads(row["result"]) if row else None
