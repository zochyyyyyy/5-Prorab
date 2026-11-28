import sqlite3
from datetime import datetime

from fastapi import APIRouter, Depends, Response

from app.api.deps import get_db
from app.api.schemas.changes import ChangeList, SeenRequest
from app.core import clock
from app.storage.repositories import changes as changes_repo

router = APIRouter(tags=["changes"])


@router.get("/changes", response_model=ChangeList)
def list_changes(
    since: datetime | None = None,
    unseen: bool | None = None,
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    if since and since.tzinfo is None:
        since = since.replace(tzinfo=clock.TZ)
    return {"changes": changes_repo.list_all(conn, since, unseen)}


@router.post("/changes/seen", status_code=204)
def mark_seen(body: SeenRequest, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    changes_repo.mark_seen(conn, body.ids)
    return Response(status_code=204)
