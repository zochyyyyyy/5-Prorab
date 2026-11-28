import re
import sqlite3
from datetime import datetime

from app.core import clock


def to_dict(row: sqlite3.Row) -> dict:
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


def list_all(
    conn: sqlite3.Connection, since: datetime | None = None, unseen: bool | None = None
) -> list[dict]:
    """Newest first."""
    out = []
    for row in conn.execute("SELECT * FROM changes ORDER BY seq DESC").fetchall():
        if unseen is True and row["seen"]:
            continue
        if unseen is False and not row["seen"]:
            continue
        if since and clock.parse(row["detected_at"]) < since:
            continue
        out.append(to_dict(row))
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
