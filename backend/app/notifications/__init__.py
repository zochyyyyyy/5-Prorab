"""Notifications: after each sync every user gets one message with what changed in their
courses, on the channels they connected (their Discord webhook, their e-mail)."""

import logging
import re
import sqlite3
import threading
from datetime import datetime, timedelta

from app.core import clock
from app.core.config import Settings
from app.notifications.channels import discord, email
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


def _email_key(user_id: int) -> str:
    return f"email:{user_id}"


def email_on(conn: sqlite3.Connection, user_id: int) -> bool:
    return bool(kv.get(conn, _email_key(user_id)))


def set_email(conn: sqlite3.Connection, user_id: int, on: bool) -> None:
    if on:
        kv.put(conn, _email_key(user_id), True)
    else:
        conn.execute("DELETE FROM settings WHERE key = ?", (_email_key(user_id),))


def deliver(
    conn: sqlite3.Connection,
    settings: Settings,
    user_id: int,
    text: str,
    errors: list[str] | None = None,
) -> list[str]:
    """Sends to every channel the user connected; returns the channels that worked.
    Failures are logged and, if `errors` is given, added to it ("email: <reason>")."""
    from app.storage.repositories import users as users_repo

    sent = []
    failed = errors if errors is not None else []
    if url := webhook(conn, user_id):
        try:
            discord.send(url, text)
            sent.append("discord")
        except discord.NotifyError as exc:
            log.warning("discord for user %s: %s", user_id, exc)
            failed.append(f"discord: {exc}")
    row = users_repo.by_id(conn, user_id)
    if row and email_on(conn, user_id) and "@" in row["email"]:
        subject = text.split("\n", 1)[0].replace("**", "").lstrip("📚⏰ ").strip()
        try:
            email.send(settings, row["email"], subject, text)
            sent.append("email")
        except email.NotifyError as exc:
            log.warning("e-mail for user %s: %s", user_id, exc)
            failed.append(f"email: {exc}")
    return sent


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
    """One message per user with a connected channel; returns how many users got it."""
    conn = connect(settings.database_path)
    reached = 0
    try:
        keys = conn.execute(
            "SELECT key FROM settings WHERE key LIKE 'discord:%' OR key LIKE 'email:%'"
        ).fetchall()
        users = sorted({int(r["key"].split(":")[1]) for r in keys})
        tasks = {r["id"]: loads(r["data"], {}) for r in tasks_repo.rows(conn, include_removed=True)}
        for user_id in users:
            text = message(settings.app_name, for_user(conn, user_id, changes), tasks)
            if text and deliver(conn, settings, user_id, text):
                reached += 1
    finally:
        conn.close()
    return reached
