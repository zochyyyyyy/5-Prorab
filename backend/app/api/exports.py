import sqlite3

from fastapi import APIRouter, Depends, Response

from app import clock
from app.api.deps import get_db, get_settings
from app.api.errors import ApiError
from app.api.schemas import Receipt
from app.config import Settings
from app.exports.ics import build_calendar
from app.exports.receipt import build_receipt
from app.store import repos

router = APIRouter(tags=["exports"])

STATUSES = {"proposed", "confirmed", "dismissed", "done"}


@router.get("/calendar.ics", response_class=Response)
def calendar(
    status: str = "confirmed",
    conn: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    wanted = {s.strip() for s in status.split(",") if s.strip()}
    if not wanted or wanted - STATUSES:
        raise ApiError(
            422, "validation_error", f"status must be a comma list of {sorted(STATUSES)}"
        )
    tasks = [t for t in repos.list_tasks(conn) if t["status"] in wanted]
    body = build_calendar(tasks, settings.app_name, clock.now())
    return Response(
        content=body,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'inline; filename="easyschool.ics"'},
    )


@router.get("/receipt", response_model=Receipt)
def receipt(
    conn: sqlite3.Connection = Depends(get_db), settings: Settings = Depends(get_settings)
) -> dict:
    pages = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
    return build_receipt(
        settings.app_name,
        repos.last_sync(conn),
        repos.list_sources(conn),
        pages,
        repos.list_tasks(conn),
    )
