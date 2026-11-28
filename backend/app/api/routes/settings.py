import sqlite3

from fastapi import APIRouter, Depends

from app.api.deps import get_db
from app.api.schemas.reminders import ReminderSettings
from app.storage.repositories import reminder_settings

router = APIRouter(tags=["settings"])


@router.get(
    "/settings/reminders", response_model=ReminderSettings, response_model_exclude_none=True
)
def get_reminders(conn: sqlite3.Connection = Depends(get_db)) -> dict:
    return reminder_settings.get(conn)


@router.put(
    "/settings/reminders", response_model=ReminderSettings, response_model_exclude_none=True
)
def put_reminders(body: ReminderSettings, conn: sqlite3.Connection = Depends(get_db)) -> dict:
    return reminder_settings.put(conn, body.model_dump(by_alias=True, exclude_none=True))
