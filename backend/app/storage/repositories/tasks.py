"""Stored tasks: `data` is what the sources say (contract fields), the other columns are the
student's own decisions (status, overrides, conflict resolution) and bookkeeping."""

import sqlite3

from app.core import clock
from app.storage.db import dumps


def rows(conn: sqlite3.Connection, include_removed: bool = False) -> list[sqlite3.Row]:
    sql = "SELECT * FROM tasks" + ("" if include_removed else " WHERE removed_at IS NULL")
    return conn.execute(sql).fetchall()


def row(conn: sqlite3.Connection, task_id: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM tasks WHERE id = ? AND removed_at IS NULL", (task_id,)
    ).fetchone()


def insert(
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


def update_from_sources(
    conn: sqlite3.Connection, task_id: str, data: dict, source_ids: list[str], now: str | None
) -> None:
    """New source data for a task; `now` is None when nothing visible changed."""
    sql = "UPDATE tasks SET data = ?, source_ids = ?, missing_syncs = 0, removed_at = NULL"
    args: list = [dumps(data), dumps(source_ids)]
    if now is not None:
        sql += ", updated_at = ?"
        args.append(now)
    conn.execute(sql + " WHERE id = ?", [*args, task_id])


def mark_missing(conn: sqlite3.Connection, task_id: str, missing: int, removed_at: str | None):
    conn.execute(
        "UPDATE tasks SET missing_syncs = ?, removed_at = ? WHERE id = ?",
        (missing, removed_at, task_id),
    )


def update_user_state(
    conn: sqlite3.Connection,
    task_id: str,
    *,
    status: str | None = None,
    overrides: dict | None = None,
    resolution: dict | None = None,
) -> None:
    sets, args = ["updated_at = ?"], [clock.iso(clock.now())]
    if status is not None:
        sets.append("status = ?")
        args.append(status)
    if overrides is not None:
        sets.append("overrides = ?")
        args.append(dumps(overrides))
    if resolution is not None:
        sets.append("resolution = ?")
        args.append(dumps(resolution))
    conn.execute(f"UPDATE tasks SET {', '.join(sets)} WHERE id = ?", [*args, task_id])
