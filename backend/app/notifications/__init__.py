"""Notifications: each user's Discord webhook gets one message per sync with what changed in
their courses."""

import logging
import re
import sqlite3
import threading
from datetime import datetime, timedelta

from app.core import clock
from app.core.config import Settings
from app.notifications.channels import discord
from app.scrapers.portals.simulator import PORTAL_SOURCE_IDS
from app.storage.db import connect, loads
from app.storage.repositories import kv
from app.storage.repositories import tasks as tasks_repo

log = logging.getLogger(__name__)
WEBHOOK_RE = re.compile(
    r"^https://(discord\.com|discordapp\.com|ptb\.discord\.com)/api/webhooks/\d+/[\w-]+$"
)
LABELS = {
    "created": "🆕 New",
    "deadline_changed": "⏰ Deadline moved",
    "updated": "✏️ Updated",
    "conflict": "⚠️ Sources disagree",
    "removed": "🗑️ Removed",
}
MAX_LINES = 15


def _key(user_id: int) -> str:
    return f"discord:{user_id}"


def webhook(conn: sqlite3.Connection, user_id: int) -> str | None:
    value = kv.get(conn, _key(user_id))
    return value.get("webhook") if isinstance(value, dict) else None


def set_webhook(conn: sqlite3.Connection, user_id: int, url: str | None) -> None:
    if url is None:
        conn.execute("DELETE FROM settings WHERE key = ?", (_key(user_id),))
    else:
        kv.put(conn, _key(user_id), {"webhook": url})


def _when(value: str | None) -> str:
    return clock.parse(value).strftime("%a %d.%m. %H:%M") if value else "no date"


def message(app_name: str, changes: list[dict], tasks: dict[str, dict]) -> str | None:
    lines = []
    for c in changes[:MAX_LINES]:
        task = tasks.get(c["task_id"], {})
        course = c.get("course_code") or task.get("course_code", "")
        line = f"{LABELS.get(c['kind'], c['kind'])} · **{course}** {task.get('title', '')}"
        if c["kind"] == "deadline_changed":
            line += f": {_when(c.get('old_value'))} → {_when(c.get('new_value'))}"
        elif c["kind"] == "created" and task.get("deadline"):
            line += f" (due {_when(task['deadline'])})"
        lines.append(line)
    if not lines:
        return None
    more = len(changes) - MAX_LINES
    tail = [f"…and {more} more in {app_name}."] if more > 0 else []
    return "\n".join([f"📚 **{app_name}**: what changed in your courses", *lines, *tail])


def _in(delta: timedelta) -> str:
    hours = int(delta.total_seconds() // 3600)
    return f"in {hours // 24} days" if hours >= 48 else f"in {hours} hours" if hours else "now"


def example_reminder(app_name: str, tasks: list[dict], now: datetime) -> str | None:
    """What a reminder looks like: the next open deadline plus the 7 days after it (demo)."""
    open_ = sorted(
        (
            t
            for t in tasks
            if t["status"] in ("proposed", "confirmed")
            and t["deadline"]
            and clock.parse(t["deadline"]) >= now
        ),
        key=lambda t: t["deadline"],
    )
    if not open_:
        return None
    first = open_[0]
    due = clock.parse(first["deadline"])
    lines = [
        f"⏰ **{app_name} reminder** · {_in(due - now)}",
        f"**{first['course_code']}** {first['title']}",
        f"Due {_when(first['deadline'])}"
        + (f" · {first['points_max']:g} pts" if first.get("points_max") else "")
        + (f" · submit in {first['submit_where']}" if first.get("submit_where") else ""),
    ]
    week = [t for t in open_[1:] if clock.parse(t["deadline"]) < now + timedelta(days=7)]
    if week:
        lines.append("")
        lines.append("Also in the next 7 days:")
        lines += [
            f"• {_when(t['deadline'])} · **{t['course_code']}** {t['title']}" for t in week[:6]
        ]
    return "\n".join(lines)


def for_user(conn: sqlite3.Connection, user_id: int, changes: list[dict]) -> list[dict]:
    from app.services import accounts

    user = accounts.load(conn, user_id)
    if user is None:
        return []
    return [
        c
        for c in changes
        if c.get("course_code") in user.courses
        and (user.portals_connected or c.get("source_id") not in PORTAL_SOURCE_IDS)
    ]


def after_sync(settings: Settings, changes: list[dict]) -> None:
    """Sends in the background so a slow Discord never slows the sync down."""
    if changes:
        threading.Thread(target=send_all, args=(settings, changes), daemon=True).start()


def send_all(settings: Settings, changes: list[dict]) -> int:
    conn = connect(settings.database_path)
    sent = 0
    try:
        rows = conn.execute("SELECT key, value FROM settings WHERE key LIKE 'discord:%'")
        tasks = {r["id"]: loads(r["data"], {}) for r in tasks_repo.rows(conn, include_removed=True)}
        for row in rows.fetchall():
            url = (loads(row["value"], {}) or {}).get("webhook")
            mine = for_user(conn, int(row["key"].split(":")[1]), changes)
            text = message(settings.app_name, mine, tasks)
            if not (url and text):
                continue
            try:
                discord.send(url, text)
                sent += 1
            except discord.NotifyError as exc:
                log.warning("discord for %s: %s", row["key"], exc)
    finally:
        conn.close()
    return sent
