import sqlite3
from dataclasses import asdict

from fastapi import APIRouter, Depends, Request, Response

from app.api.deps import SESSION_COOKIE, current_user, get_db, get_settings, session_token
from app.api.schemas.auth import Credentials, Me, SubscriptionList, SubscriptionUpdate
from app.core.config import Settings
from app.core.errors import ApiError
from app.scrapers.portals import simulator as portals
from app.services import accounts
from app.services.accounts import User
from app.storage.db import transaction
from app.storage.repositories import sessions as sessions_repo
from app.storage.repositories import subscriptions as subscriptions_repo

router = APIRouter(tags=["auth"])


def _logged_in(
    response: Response, conn: sqlite3.Connection, settings: Settings, body: Credentials
) -> dict:
    token = accounts.login(conn, settings, body.email, body.password)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_days * 86400,
        httponly=True,
        samesite="lax",
    )
    user_id = sessions_repo.user_id(conn, token)
    user = accounts.load(conn, user_id) if user_id is not None else None
    return asdict(user) if user else {}


@router.post("/auth/register", status_code=201, response_model=Me)
def register(
    body: Credentials,
    response: Response,
    conn: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    accounts.register(conn, settings, body.email, body.password)
    return _logged_in(response, conn, settings, body)


@router.post("/auth/login", response_model=Me)
def login(
    body: Credentials,
    response: Response,
    conn: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    return _logged_in(response, conn, settings, body)


@router.post("/auth/logout", status_code=204)
def logout(request: Request, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    if token := session_token(request):
        sessions_repo.delete(conn, token)
    response = Response(status_code=204)
    response.delete_cookie(SESSION_COOKIE)
    return response


@router.get("/auth/me", response_model=Me)
def me(user: User = Depends(current_user)) -> dict:
    return asdict(user)


@router.put("/portals", response_model=Me)
def connect_portals(
    user: User = Depends(current_user),
    conn: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Connect Moodle, MAIS and school mail (simulated: the demo student's accounts); the
    courses the student is enrolled in (MAIS) are added to their subscriptions."""
    try:
        enrolled = portals.enrolled_courses(settings)
    except portals.PortalError as exc:
        raise ApiError(502, "portal_unreachable", str(exc)) from exc
    with transaction(conn):
        accounts.set_portals(conn, user.id, True)
        subscriptions_repo.replace(conn, user.id, [*user.courses, *enrolled])
    return asdict(accounts.load(conn, user.id))


@router.delete("/portals", response_model=Me)
def disconnect_portals(
    user: User = Depends(current_user), conn: sqlite3.Connection = Depends(get_db)
) -> dict:
    accounts.set_portals(conn, user.id, False)
    return asdict(accounts.load(conn, user.id))


@router.get("/subscriptions", response_model=SubscriptionList)
def list_subscriptions(
    user: User = Depends(current_user),
    conn: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    mine = set(user.courses)
    catalog = accounts.catalog(conn, settings)
    return {"courses": [{**c, "subscribed": c["code"] in mine} for c in catalog]}


@router.put("/subscriptions", response_model=SubscriptionList)
def put_subscriptions(
    body: SubscriptionUpdate,
    user: User = Depends(current_user),
    conn: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    known = {c["code"] for c in accounts.catalog(conn, settings)}
    if unknown := sorted(set(body.courses) - known):
        raise ApiError(422, "unknown_course", f"unknown course: {', '.join(unknown)}")
    with transaction(conn):
        subscriptions_repo.replace(conn, user.id, body.courses)
    chosen = set(body.courses)
    return {
        "courses": [
            {**c, "subscribed": c["code"] in chosen} for c in accounts.catalog(conn, settings)
        ]
    }
