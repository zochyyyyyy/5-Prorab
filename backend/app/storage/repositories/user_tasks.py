"""What each student decided about a shared task: status, own values, conflict resolution."""

import sqlite3

from app.core import clock
from app.storage.db import dumps


def all_for(conn: sqlite3.Connection, user_id: int) -> dict[str, sqlite3.Row]:
    rows = conn.execute("SELECT * FROM user_tasks WHERE user_id = ?", (user_id,))
    return {r["task_id"]: r for r in rows}


def get(conn: sqlite3.Connection, user_id: int, task_id: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM user_tasks WHERE user_id = ? AND task_id = ?", (user_id, task_id)
    ).fetchone()


def update(
    conn: sqlite3.Connection,
    user_id: int,
    task_id: str,
    *,
    status: str | None = None,
    overrides: dict | None = None,
    resolution: dict | None = None,
) -> None:
    now = clock.iso(clock.now())
    conn.execute(
        "INSERT OR IGNORE INTO user_tasks (user_id, task_id, updated_at) VALUES (?, ?, ?)",
        (user_id, task_id, now),
    )
    sets, args = ["updated_at = ?"], [now]
    if status is not None:
        sets.append("status = ?")
        args.append(status)
    if overrides is not None:
        sets.append("overrides = ?")
        args.append(dumps(overrides))
    if resolution is not None:
        sets.append("resolution = ?")
        args.append(dumps(resolution))
    conn.execute(
        f"UPDATE user_tasks SET {', '.join(sets)} WHERE user_id = ? AND task_id = ?",
        [*args, user_id, task_id],
    )
