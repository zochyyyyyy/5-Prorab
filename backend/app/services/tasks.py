"""Tasks as the API returns them: what the sources say + the student's own decisions +
flags from unseen changes + reminder times. Without a user: the shared view nobody decided on."""

import sqlite3
from datetime import datetime, timedelta

from app.core import clock
from app.domain.reminders import reminder_times
from app.scrapers.portals.simulator import PORTAL_SOURCE_IDS
from app.services.accounts import User
from app.storage.db import loads
from app.storage.repositories import changes as changes_repo
from app.storage.repositories import reminder_settings
from app.storage.repositories import tasks as tasks_repo
from app.storage.repositories import user_tasks as user_tasks_repo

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
STALE_AFTER = timedelta(days=7)


def _stale(task: dict, now: datetime) -> bool:
    """An old lab prep ("Úloha 6.1 – Príprava na ďalšie cvičenie"): no points, never decided on,
    deadline over a week ago. History, not a to-do. Graded work stays visible."""
    deadline = task["deadline"]
    if task["points_max"] is not None or task["kind"] in ("exam", "test", "exam_registration"):
        return False
    return (
        task["status"] == "proposed"
        and bool(deadline)
        and clock.parse(deadline) < now - STALE_AFTER
    )


def _without_portals(row: sqlite3.Row, data: dict) -> dict | None:
    """A user who has not connected the portals sees only what public course pages say."""
    if all(s in PORTAL_SOURCE_IDS for s in loads(row["source_ids"], [])):
        return None
    data["evidence"] = [e for e in data["evidence"] if e.get("source_id") not in PORTAL_SOURCE_IDS]
    conflict = data["conflict"]
    if conflict:
        values = [v for v in conflict["values"] if v["source_id"] not in PORTAL_SOURCE_IDS]
        if len(values) < 2:
            data["conflict"] = None
            data["flags"] = [f for f in data["flags"] if f != "conflict"]
            if values:
                data["deadline"] = values[0]["value"]
        else:
            data["conflict"] = {**conflict, "values": values}
    data["submission_status"] = "unknown"
    return data


def present(
    row: sqlite3.Row,
    mine: sqlite3.Row | None,
    unseen: set[str],
    settings: dict,
    now: datetime,
    portals: bool = True,
) -> dict | None:
    data: dict | None = {**TASK_DEFAULTS, **loads(row["data"], {})}
    if not portals:
        data = _without_portals(row, data)
        if data is None:
            return None
    overrides: dict = loads(mine["overrides"], {}) if mine else {}
    resolution: dict | None = loads(mine["resolution"]) if mine else None
    # handed in according to Moodle counts as done until the student decides otherwise
    default = "done" if data["submission_status"] == "submitted" else "proposed"
    status = mine["status"] if mine else default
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
    data["status"] = status
    data["id"] = row["id"]
    data["updated_at"] = max(row["updated_at"], mine["updated_at"]) if mine else row["updated_at"]

    reminders: list[str] = []
    if data["deadline"] and status != "dismissed":
        times = reminder_times(
            clock.parse(data["deadline"]), data["kind"], data["course_code"], settings, now
        )
        reminders = [clock.iso(t) for t in times]
    data["reminders"] = reminders
    return data


def list_tasks(conn: sqlite3.Connection, user: User | None = None) -> list[dict]:
    """The user's tasks: only courses they subscribe to."""
    now = clock.now()
    uid = user.id if user else None
    unseen = changes_repo.unseen_kinds(conn, uid)
    settings = reminder_settings.get(conn, uid)
    mine = user_tasks_repo.all_for(conn, user.id) if user else {}
    rows = tasks_repo.rows(conn)
    if user is not None:
        wanted = set(user.courses)
        rows = [r for r in rows if loads(r["data"], {}).get("course_code") in wanted]
    portals = user.portals_connected if user else True
    out = [
        present(r, mine.get(r["id"]), unseen.get(r["id"], set()), settings, now, portals)
        for r in rows
    ]
    return [t for t in out if t is not None and not _stale(t, now)]


def get_task(conn: sqlite3.Connection, user: User, task_id: str) -> dict | None:
    row = tasks_repo.row(conn, task_id)
    if row is None or loads(row["data"], {}).get("course_code") not in user.courses:
        return None
    unseen = changes_repo.unseen_kinds(conn, user.id).get(task_id, set())
    mine = user_tasks_repo.get(conn, user.id, task_id)
    settings = reminder_settings.get(conn, user.id)
    return present(row, mine, unseen, settings, clock.now(), user.portals_connected)
