import sqlite3
from datetime import datetime

from fastapi import APIRouter, Depends, Response

from app.api.deps import current_user, get_db
from app.api.schemas.changes import ChangeList, SeenRequest
from app.core import clock
from app.scrapers.portals.simulator import PORTAL_SOURCE_IDS
from app.services.accounts import User
from app.storage.repositories import changes as changes_repo

router = APIRouter(tags=["changes"])


@router.get("/changes", response_model=ChangeList)
def list_changes(
    since: datetime | None = None,
    unseen: bool | None = None,
    user: User = Depends(current_user),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    if since and since.tzinfo is None:
        since = since.replace(tzinfo=clock.TZ)
    changes = changes_repo.list_all(conn, user.id, user.courses, since, unseen)
    if not user.portals_connected:
        changes = [c for c in changes if c["source_id"] not in PORTAL_SOURCE_IDS]
    return {"changes": changes}


@router.post("/changes/seen", status_code=204)
def mark_seen(
    body: SeenRequest,
    user: User = Depends(current_user),
    conn: sqlite3.Connection = Depends(get_db),
) -> Response:
    changes_repo.mark_seen(conn, user.id, body.ids)
    return Response(status_code=204)
