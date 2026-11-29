import sqlite3

from fastapi import APIRouter, Depends, Response

from app.api.deps import calendar_user, current_user, get_db, get_settings
from app.api.schemas.receipt import Receipt
from app.core import clock
from app.core.config import Settings
from app.core.errors import ApiError
from app.exports.calendar import build_calendar
from app.exports.receipt import build_receipt
from app.services import tasks as task_views
from app.services.accounts import User
from app.storage.repositories import documents as documents_repo
from app.storage.repositories import sources as sources_repo
from app.storage.repositories import syncs as syncs_repo

router = APIRouter(tags=["exports"])

STATUSES = {"proposed", "confirmed", "dismissed", "done"}


@router.get("/calendar.ics", response_class=Response)
def calendar(
    status: str = "proposed,confirmed",
    user: User = Depends(calendar_user),
    conn: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    wanted = {s.strip() for s in status.split(",") if s.strip()}
    if not wanted or wanted - STATUSES:
        raise ApiError(
            422, "validation_error", f"status must be a comma list of {sorted(STATUSES)}"
        )
    tasks = [t for t in task_views.list_tasks(conn, user) if t["status"] in wanted]
    body = build_calendar(tasks, settings.app_name, clock.now())
    return Response(
        content=body,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'inline; filename="easyschool.ics"'},
    )


@router.get("/receipt", response_model=Receipt)
def receipt(
    user: User = Depends(current_user),
    conn: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    return build_receipt(
        settings.receipt_file,
        settings.app_name,
        syncs_repo.last(conn),
        sources_repo.list_all(conn),
        documents_repo.count(conn),
        task_views.list_tasks(conn, user),
    )
