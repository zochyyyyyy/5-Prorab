import re
import sqlite3
from datetime import datetime

from app.core import clock


def to_dict(row: sqlite3.Row, seen: bool) -> dict:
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
        "seen": seen,
    }


def add(conn: sqlite3.Connection, change: dict) -> None:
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


def _seen(conn: sqlite3.Connection, user_id: int) -> set[int]:
    rows = conn.execute("SELECT seq FROM seen_changes WHERE user_id = ?", (user_id,))
    return {r["seq"] for r in rows}


def list_all(
    conn: sqlite3.Connection,
    user_id: int,
    courses: list[str],
    since: datetime | None = None,
    unseen: bool | None = None,
) -> list[dict]:
    """Newest first, only for the given courses; `seen` is per student."""
    seen, wanted = _seen(conn, user_id), set(courses)
    out = []
    for row in conn.execute("SELECT * FROM changes ORDER BY seq DESC").fetchall():
        if row["course_code"] not in wanted:
            continue
        is_seen = row["seq"] in seen
        if unseen is not None and is_seen == unseen:
            continue
        if since and clock.parse(row["detected_at"]) < since:
            continue
        out.append(to_dict(row, is_seen))
    return out


def mark_seen(conn: sqlite3.Connection, user_id: int, ids: list[str]) -> None:
    seqs = [int(i[4:]) for i in ids if re.fullmatch(r"chg_\d+", i)]
    conn.executemany(
        "INSERT OR IGNORE INTO seen_changes (user_id, seq)"
        " SELECT ?, seq FROM changes WHERE seq = ?",
        [(user_id, s) for s in seqs],
    )


def unseen_kinds(conn: sqlite3.Connection, user_id: int | None) -> dict[str, set[str]]:
    """task id -> kinds of changes the student has not looked at (None: nobody has)."""
    seen = _seen(conn, user_id) if user_id is not None else set()
    out: dict[str, set[str]] = {}
    for row in conn.execute("SELECT seq, task_id, kind FROM changes"):
        if row["seq"] not in seen:
            out.setdefault(row["task_id"], set()).add(row["kind"])
    return out
