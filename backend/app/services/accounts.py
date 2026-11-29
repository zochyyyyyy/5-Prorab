"""Accounts: sign-up, log-in and the course subscriptions of a student."""

import sqlite3
from dataclasses import dataclass

from app.core.config import Settings
from app.core.errors import ApiError
from app.core.security import verify_password
from app.domain.courses import profile_courses
from app.storage.db import loads, transaction
from app.storage.repositories import kv
from app.storage.repositories import sessions as sessions_repo
from app.storage.repositories import sources as sources_repo
from app.storage.repositories import subscriptions as subscriptions_repo
from app.storage.repositories import tasks as tasks_repo
from app.storage.repositories import users as users_repo

MIN_PASSWORD = 4


@dataclass(frozen=True)
class User:
    id: int
    email: str
    is_admin: bool
    courses: list[str]
    portals_connected: bool = False


def load(conn: sqlite3.Connection, user_id: int) -> User | None:
    row = users_repo.by_id(conn, user_id)
    if row is None:
        return None
    courses = subscriptions_repo.courses(conn, user_id)
    connected = bool(kv.get(conn, portals_key(user_id)))
    return User(row["id"], row["email"], bool(row["is_admin"]), courses, connected)


def portals_key(user_id: int) -> str:
    return f"portals:{user_id}"


def set_portals(conn: sqlite3.Connection, user_id: int, connected: bool) -> None:
    """Simulated portal login: Moodle, MAIS and mail of the demo student (SIMULATION)."""
    if connected:
        kv.put(conn, portals_key(user_id), True)
    else:
        conn.execute("DELETE FROM settings WHERE key = ?", (portals_key(user_id),))


def courses_with_sources(conn: sqlite3.Connection) -> list[str]:
    """Courses with their own page, plus courses the portals (Moodle, mail, MAIS) gave tasks for."""
    pages = {r["course_code"] for r in sources_repo.rows(conn) if r["course_code"]}
    tasked = {loads(r["data"], {}).get("course_code") for r in tasks_repo.rows(conn)}
    return sorted((pages | tasked) - {None, ""})


def catalog(conn: sqlite3.Connection, settings: Settings) -> list[dict]:
    """Courses a student can subscribe to: the school profile plus any course with a source."""
    known = profile_courses(settings.profile)
    with_sources = set(courses_with_sources(conn))
    codes = sorted(set(known) | with_sources, key=lambda c: (c not in with_sources, c))
    return [
        {"code": c, "name": known.get(c, {}).get("name") or c, "has_source": c in with_sources}
        for c in codes
    ]


def register(conn: sqlite3.Connection, settings: Settings, email: str, password: str) -> int:
    if not settings.allow_signup:
        raise ApiError(403, "signup_closed", "sign-up is turned off on this server")
    email = email.strip()
    if "@" not in email or len(email) > 254:
        raise ApiError(422, "validation_error", "enter a valid email address")
    if len(password) < MIN_PASSWORD:
        raise ApiError(
            422, "validation_error", f"the password needs at least {MIN_PASSWORD} characters"
        )
    with transaction(conn):
        if users_repo.by_email(conn, email):
            raise ApiError(409, "email_taken", "an account with this email already exists")
        user_id = users_repo.create(conn, email, password)
        subscriptions_repo.replace(conn, user_id, courses_with_sources(conn))
    return user_id


def login(conn: sqlite3.Connection, settings: Settings, email: str, password: str) -> str:
    row = users_repo.by_email(conn, email)
    if row is None or not verify_password(password, row["password_hash"]):
        raise ApiError(401, "invalid_credentials", "wrong email or password")
    return sessions_repo.create(conn, row["id"], settings.session_days)


def ensure_admin(conn: sqlite3.Connection, settings: Settings) -> None:
    if not (settings.admin_email and settings.admin_password):
        return
    with transaction(conn):
        fresh = users_repo.by_email(conn, settings.admin_email) is None
        user_id = users_repo.ensure_admin(conn, settings.admin_email, settings.admin_password)
        if fresh:
            subscriptions_repo.replace(conn, user_id, courses_with_sources(conn))
