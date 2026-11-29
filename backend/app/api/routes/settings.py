import sqlite3

from fastapi import APIRouter, Depends

from app.api.deps import current_user, get_db
from app.api.schemas.reminders import ReminderSettings
from app.services.accounts import User
from app.storage.repositories import reminder_settings

router = APIRouter(tags=["settings"])


@router.get(
    "/settings/reminders", response_model=ReminderSettings, response_model_exclude_none=True
)
def get_reminders(
    user: User = Depends(current_user), conn: sqlite3.Connection = Depends(get_db)
) -> dict:
    return reminder_settings.get(conn, user.id)


@router.put(
    "/settings/reminders", response_model=ReminderSettings, response_model_exclude_none=True
)
def put_reminders(
    body: ReminderSettings,
    user: User = Depends(current_user),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    return reminder_settings.put(conn, user.id, body.model_dump(by_alias=True, exclude_none=True))
