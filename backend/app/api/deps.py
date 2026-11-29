import sqlite3
from collections.abc import Iterator

from fastapi import Depends, Request

from app.core.config import Settings
from app.core.errors import ApiError
from app.services import accounts
from app.services.accounts import User
from app.storage.db import connect
from app.storage.repositories import sessions as sessions_repo

SESSION_COOKIE = "easyschool_session"


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_db(request: Request) -> Iterator[sqlite3.Connection]:
    conn = connect(request.app.state.settings.database_path)
    try:
        yield conn
    finally:
        conn.close()


def session_token(request: Request) -> str | None:
    """The session cookie, or `Authorization: Bearer <token>` for scripts and Swagger."""
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip() or None
    return request.cookies.get(SESSION_COOKIE)


def _user(conn: sqlite3.Connection, token: str | None) -> User:
    user_id = sessions_repo.user_id(conn, token) if token else None
    user = accounts.load(conn, user_id) if user_id is not None else None
    if user is None:
        raise ApiError(401, "unauthorized", "log in first")
    return user


def current_user(request: Request, conn: sqlite3.Connection = Depends(get_db)) -> User:
    return _user(conn, session_token(request))


def calendar_user(
    request: Request, token: str | None = None, conn: sqlite3.Connection = Depends(get_db)
) -> User:
    """Calendar apps cannot log in, so the subscribe link carries the session token."""
    return _user(conn, token or session_token(request))


def admin_user(user: User = Depends(current_user)) -> User:
    if not user.is_admin:
        raise ApiError(403, "forbidden", "only the admin can do this")
    return user
