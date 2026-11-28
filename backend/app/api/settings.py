import sqlite3

from fastapi import APIRouter, Depends

from app.api.deps import get_db
from app.api.schemas import ReminderSettings
from app.store import repos

router = APIRouter(tags=["settings"])


@router.get(
    "/settings/reminders", response_model=ReminderSettings, response_model_exclude_none=True
)
def get_reminders(conn: sqlite3.Connection = Depends(get_db)) -> dict:
    return repos.get_reminder_settings(conn)


@router.put(
    "/settings/reminders", response_model=ReminderSettings, response_model_exclude_none=True
)
def put_reminders(body: ReminderSettings, conn: sqlite3.Connection = Depends(get_db)) -> dict:
    return repos.put_reminder_settings(conn, body.model_dump(by_alias=True, exclude_none=True))
